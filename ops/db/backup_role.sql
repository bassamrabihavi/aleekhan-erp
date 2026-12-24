-- The role that takes the logical backup (pg_dump), docs/ops/DB_ROLES.md. Reads every table, writes nothing.
-- The read-only role of roles.sql cannot do it: it may not read the pay tables. Needs PostgreSQL 14 or later.
--
-- Run ONCE per database as a cluster admin:
--   psql -v ON_ERROR_STOP=1 -v db=<database> -v backup=<backup_role> -f ops/db/backup_role.sql
-- Created NOLOGIN and WITHOUT a password, as the roles of roles.sql: the operator enables login himself.
\set ON_ERROR_STOP 1

CREATE ROLE :"backup" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT pg_read_all_data TO :"backup";
GRANT CONNECT ON DATABASE :"db" TO :"backup";
