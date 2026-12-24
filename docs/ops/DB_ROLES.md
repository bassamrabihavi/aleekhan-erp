# Database roles - least privilege (PHASE_00 / 00.7)

PHASE_01 / 01.2 extends `ops/db/grants.sql` for the identity/org/workflow/document/parameter/job tables (no hard
delete, append-only history and evidence, migration-only catalogues, EXECUTE on the parameter functions) - table
in `docs/db/ERD.md` section 6; `ops/db/roles_check.sh` proves each rule as the app role.

SECURITY_BASELINE 4: "least privileged service accounts"; 2: "logs append-only under restricted roles".

| Role | Used by | Privileges |
|---|---|---|
| `owner` (e.g. `aleekhan_owner`) | `manage.py migrate` only (deploy step) | owns database, schema `public` and every object; DDL |
| `app` (e.g. `aleekhan_app`) | web + worker processes at runtime | `CONNECT`; schema `USAGE`; `SELECT/INSERT/UPDATE/DELETE` on tables, sequences `USAGE/SELECT`; **no** DDL, not owner (cannot `ALTER ... DISABLE TRIGGER`, `DROP`, `TRUNCATE`); audit + compensation tables: `INSERT/SELECT` only; inbox: no `UPDATE`; `django_migrations` / `platform_schema_meta`: read only; `statement_timeout = 30s` |
| `ro` (e.g. `aleekhan_readonly`) | reporting / support; **not for backups** | `SELECT` only, not on the pay tables of PHASE_10 and the stored answers (below), `default_transaction_read_only = on`, `statement_timeout = 120s` |
| `backup` (e.g. `aleekhan_backup`) | the `pg_dump` job and the comparison of rows after a restore | `SELECT` on every table, view and sequence of schema `public` of this database, also of later migrations; `CONNECT`; no write, no function, no temporary table, no large object; `default_transaction_read_only = on`; `ops/db/backup_role.sql` |

A `pg_dump` with `ro` stops with "permission denied"; one with `backup` works. Both are tried by `ops/backup/phase10_drill.sh`. `backup` reads
everything in this database, pay only encrypted: whoever has it needs the same care as the backups. It cannot read the password hashes
of the roles (`pg_authid`), so a new server needs the roles and their passwords from the secret store, not from the dump. It is not
`pg_read_all_data`, which holds for the whole cluster. Like every role it can still connect to a database that lets PUBLIC connect (for
example `postgres`): keep no data there.
 Base backups and WAL need a role with `REPLICATION` (IT).

None of the roles is superuser, `CREATEDB`, `CREATEROLE`, `REPLICATION` or `BYPASSRLS`. A superuser is used only
by IT for cluster administration (`SET session_replication_role = replica`, which would skip triggers, requires
superuser - the app role is refused, see the check below).

Files:
- `ops/db/roles.sql` - once per database, before the first migration (creates the roles NOLOGIN without a
  password, transfers ownership, revokes `PUBLIC`, sets default privileges).
- `ops/db/backup_role.sql` - once per database, the role for backups (IT); again after a restore:
  `psql -v ON_ERROR_STOP=1 -v db=<database> -v owner=<owner_role> -v backup=<backup_role> -f ops/db/backup_role.sql`. All three
  `-v` names are needed. A second database with the same role is fine. It also takes the right to create large objects from every role of that database; the platform uses none.
- `ops/db/grants.sql` - after **every** migration (idempotent): grants DML to `app`, narrows the append-only
  tables, read-only for `ro`.
- `ops/db/roles_check.sh` - automated proof on a throw-away database.

**Between `migrate` and `grants.sql`** the default privileges of `roles.sql` give `ro` SELECT on every new table. Run both in one
deploy step. A pay table that is dropped and created again is open to `ro` until `grants.sql` has run.

**`ro` still reads** `platform_audit_event`: ids of persons whose pay was changed or read, without a value.

**Functions.** Nobody but the owner may execute a new function; the app role gets the right by default, except for functions with owner
rights (`SECURITY DEFINER`), which `grants.sql` closes to it: they fire only as triggers and need no right for that. `ro` and `backup` may
execute none; no view uses one. Functions of the extension `btree_gist` stay open to all: they have no owner rights and read no table.
A database made before this change needs the last two statements of `roles.sql` once, and then `grants.sql`.

## Passwords

`roles.sql` never sets a password. IT enables login interactively and stores the value in the deployment secret
store (SECURITY_BASELINE 2):

```sql
ALTER ROLE aleekhan_app LOGIN;
\password aleekhan_app        -- psql prompts; scram-sha-256; nothing written to a file or history
```

The application connects as `app` (`PGUSER`/`PGPASSWORD` or `DATABASE_URL` from the secret store); the deploy
job runs migrations as `owner`, then `grants.sql`.

## Proof (`ops/db/roles_check.sh <out-dir>`)

Creates a throw-away database and three throw-away roles with a random suffix (cluster safe: the existing
admin/test login is not touched), runs `roles.sql`, migrates **as the owner role**, runs `grants.sql`, then
switches the admin session to each role with the `role` setting (`PGOPTIONS="-c role=..."`; privilege checks use
the current role exactly as for a login of that role, so no password is ever generated or stored) and checks:

- app: INSERT/SELECT audit, DML on platform tables, the Django unit of work (audit + outbox) and
  `manage.py outbox_status` work;
- app is refused: DELETE / UPDATE / TRUNCATE on the audit table, `ALTER TABLE ... DISABLE TRIGGER` (one and ALL),
  `DROP TRIGGER`, `SET session_replication_role = replica`, DELETE on compensation records, writes to
  `django_migrations`, CREATE TABLE / FUNCTION, DROP TABLE, ALTER TABLE;
- ro: SELECT works, INSERT/UPDATE/DELETE refused;
- PHASE_02 (02.2 / 02.4): serial and number counters move only forward, no hard delete of Identity / Commercial
  rows, append-only snapshots / versions, guard triggers cannot be disabled;
- PHASE_03 (03.7, REV-0324): DELETE refused on every Engineering / toolroom table of `grants.sql`, UPDATE and
  DELETE refused on the append-only evidence (cliche conflict variants, supply follow-ups / promises, toolroom
  receipts / movements / inspections, Commercial artwork decisions), guard triggers cannot be disabled or dropped;
  a consistency check proves that every PHASE_03 table with a `_no_delete` / `_append_only` trigger has the
  privilege revoked; and the PHASE_03 runtime runs as the app role: a synthetic tracker import, a DXF extraction
  run under its job run, `run_dxf_extractions --status`, `run_outbox_dispatcher --drain`, `job_status`,
  `run_housekeeping` (03.7 fix: the job lifecycle locked `platform_job_definition` with `FOR UPDATE`, which the
  app role may not do - every job start / finish failed under least privilege until `jobs.service._lock` locked
  the job run row only);
- PHASE_04 (04.2 / 04.6 / 04.7): DELETE refused on every PHASE_04 table of `grants.sql` (04.7 adds
  `engineering_bom_import_column_map`, a 04.6 gap), UPDATE and DELETE refused on the append-only evidence (raw
  time observations, corrections); objects of 0042-0045: a v4.0 publish grant for `planning_officer` is refused
  by `ck_role_permission_draft_only`, the app role cannot change a permission's MFA flag, replace or disable the
  package / production-sheet / column-map guard functions and triggers, truncate column maps or drop
  `ck_integration_source_read_only`; even the owner cannot set the Rahkaran source to `READ_WRITE`; the PHASE_04
  runtime runs as the app role (Rahkaran item import, BOM / OPC approval, observations + a correction, a BOM dry
  run under its job run);
- PHASE_05 (05.2 / 05.7): DELETE refused on every PHASE_05 master / revision / run / version / commitment table
  (05.7 adds `planning_repair_need`), UPDATE and DELETE refused on the append-only ledger, violations, committed
  instances / allocations and (05.7, a 05.6 gap) `planning_input_signal`; the app role cannot add a v5.0 grant to an
  ACTIVE role, disable / drop the 0047 / 0050 guard triggers, truncate signals, drop the committed-allocation
  exclusion or replace the guard functions; the PHASE_05 runtime runs as the app role
  (`devtools.phase05_engine.seed_phase05`: roster, solver run, approval, apply, absence, downtime, input consumer;
  `run_capacity_solves`, `run_capacity_solves --status`, `job_status`);
- PHASE_06 (06.2 / 06.7): DELETE refused on every PHASE_06 master / document table of `grants.sql` (06.7 adds
  `warehouse_input_need`, a 06.6 gap), UPDATE and DELETE refused on the append-only ledger, receipts, raw cells,
  snapshot lines, GAP allocations, ETA revisions, requirement runs / rows and (06.7, a 06.6 gap)
  `warehouse_input_signal`; a consistency check proves that every PHASE_06 table with a `_no_delete` /
  `_append_only` trigger has the privilege revoked; the app role cannot grant a WITHHELD / cross-duty v6.0 cell,
  change a permission flag, disable / drop the 0052 / 0058 / 0059 guard triggers, truncate the ledger or the input
  signals, or replace the guard functions; the PHASE_06 runtime runs as the app role
  (`devtools.phase06_engine.seed_phase06`: item import, profile approval, stock import with retries, locations, a
  move, a QA hold, a count approval, the input consumer; `job_status`, `outbox_status`);
- PHASE_10 (10.7, `ops/db/phase10_role_checks.sh`): DELETE refused to the app role on all 20 tables, UPDATE too on the 9
  append-only ones; no trigger, guard function or column of pay can be changed by it; the engine and the scheduled jobs run as
  the app role; `ro` is refused on every table and view that holds pay, reads of pay or labour rate runs, on the costing tables
  that hold a hidden labour rate, and on `platform_idempotency_record`; a labour rate from pay is in no table that `ro` may read;
- functions (REV-1344): PUBLIC may execute none of ours, the app role all but those with owner rights, also for a later function;
- `backup`: dumps the whole database, reads a later table too, has no write privilege on any relation; UPDATE of pay, CREATE TABLE, temporary
  tables, large objects, functions and password hashes are refused; the script runs twice;
- the audit triggers are still enabled and the audit rows written by the app are intact.

It always drops the database and the roles (trap). Result: `roles_check.json` + the log.

Tests (pytest) keep using the throw-away test-database owner; `conftest.audit_cleanup` disables the audit trigger
only on `test_*` databases as that owner - which is exactly what the `app` role cannot do.
