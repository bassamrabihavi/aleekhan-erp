-- The role that takes the logical backup (pg_dump) of one Aleekhan database, docs/ops/DB_ROLES.md. It reads every
-- table of schema public and writes nothing. The read-only role of roles.sql cannot do it: pay is closed to it.
--
-- Run as a cluster admin once per database, after roles.sql, and again after a restore into a new database:
--   psql -v ON_ERROR_STOP=1 -v db=<database> -v owner=<owner_role> -v backup=<backup_role> -f ops/db/backup_role.sql
-- A repeated run and a second database with the same role are fine.
--
-- Not pg_read_all_data: that right holds for the whole cluster, with the password hashes of all roles.
-- Created NOLOGIN and WITHOUT a password, as the roles of roles.sql: the operator enables login himself.
\set ON_ERROR_STOP 1

SELECT format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'backup')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'backup') \gexec
-- a role made by the first version of this script had the right for the whole cluster (a notice when it had not)
REVOKE pg_read_all_data FROM :"backup";
GRANT CONNECT ON DATABASE :"db" TO :"backup";
ALTER ROLE :"backup" IN DATABASE :"db" SET default_transaction_read_only = on;

\connect :"db"

GRANT USAGE ON SCHEMA public TO :"backup";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"backup";
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO :"backup";
-- tables of later migrations: without this the next dump would stop with an error
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public GRANT SELECT ON TABLES TO :"backup";
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public GRANT SELECT ON SEQUENCES TO :"backup";
-- PostgreSQL lets every role create large objects, which could fill the disk. The platform uses none.
REVOKE EXECUTE ON FUNCTION lo_creat(integer), lo_create(oid), lo_from_bytea(oid, bytea) FROM PUBLIC;
