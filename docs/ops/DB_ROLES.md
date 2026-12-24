# Database roles - least privilege (PHASE_00 / 00.7)

PHASE_01 / 01.2 extends `ops/db/grants.sql` for the identity/org/workflow/document/parameter/job tables (no hard
delete, append-only history and evidence, migration-only catalogues, EXECUTE on the parameter functions) - table
in `docs/db/ERD.md` section 6; `ops/db/roles_check.sh` proves each rule as the app role.

SECURITY_BASELINE 4: "least privileged service accounts"; 2: "logs append-only under restricted roles".

| Role | Used by | Privileges |
|---|---|---|
| `owner` (e.g. `aleekhan_owner`) | `manage.py migrate` only (deploy step) | owns database, schema `public` and every object; DDL |
| `app` (e.g. `aleekhan_app`) | web + worker processes at runtime | `CONNECT`; schema `USAGE`; `SELECT/INSERT/UPDATE/DELETE` on tables, sequences `USAGE/SELECT`; **no** DDL, not owner (cannot `ALTER ... DISABLE TRIGGER`, `DROP`, `TRUNCATE`); audit + compensation tables: `INSERT/SELECT` only; inbox: no `UPDATE`; `django_migrations` / `platform_schema_meta`: read only; `statement_timeout = 30s` |
| `ro` (e.g. `aleekhan_readonly`) | reporting / support / backup verification | `SELECT` only, `default_transaction_read_only = on`, `statement_timeout = 120s` |

None of the roles is superuser, `CREATEDB`, `CREATEROLE`, `REPLICATION` or `BYPASSRLS`. A superuser is used only
by IT for cluster administration (`SET session_replication_role = replica`, which would skip triggers, requires
superuser - the app role is refused, see the check below).

Files:
- `ops/db/roles.sql` - once per database, before the first migration (creates the roles NOLOGIN without a
  password, transfers ownership, revokes `PUBLIC`, sets default privileges).
- `ops/db/grants.sql` - after **every** migration (idempotent): grants DML to `app`, narrows the append-only
  tables, read-only for `ro`.
- `ops/db/roles_check.sh` - automated proof on a throw-away database.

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
- PHASE_11 (11.2 / 11.7, preparatory): DELETE refused on every PHASE_11 table of `grants.sql`, UPDATE and DELETE on the
  append-only trace (health samples, ceilings, tool calls, sources); the app role cannot insert a second gateway, switch it on without its
  conditions, replace or disable its guards, or write the permission catalogue. **11.7: the whole runtime runs as the app role**
  (`ops/backup/drill_phase11.py`): a rule and a layout published and put back by a second person, field values, a simulation by
  `run_rule_simulations`, a question by `run_ai_requests` (scripted provider), a note, `run_ai_retention` with the destruction
  of the key of a month (no grant is needed: keys are files, the record is an audit row and an event); then every runner command,
  `job_status` and `outbox_status`. No grant was missing. The permission rows for it are written by the administrator of the throw-away
  database, because DEC-134 is open and no migration creates them. The read-only role cannot run the retention;
- the audit triggers are still enabled and the audit rows written by the app are intact.

It always drops the database and the roles (trap). Result: `roles_check.json` + the log.

Tests (pytest) keep using the throw-away test-database owner; `conftest.audit_cleanup` disables the audit trigger
only on `test_*` databases as that owner - which is exactly what the `app` role cannot do.
