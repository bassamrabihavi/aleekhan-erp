#!/usr/bin/env bash
# Least-privilege role check (PHASE_00 / 00.7, docs/ops/DB_ROLES.md).
#
#   1. create a throw-away database + three throw-away roles (unique random suffix, NOLOGIN, no password)
#   2. ops/db/roles.sql, then `manage.py migrate` AS THE OWNER ROLE (PGOPTIONS="-c role=..."), then
#      ops/db/grants.sql
#   3. as the APP role: the platform write path works (unit of work: audit + outbox; PHASE_01: org insert with
#      tree trigger + history), every attempt to
#      bypass the append-only audit (DELETE/UPDATE/TRUNCATE, DISABLE TRIGGER, DROP TRIGGER,
#      session_replication_role=replica) or to run DDL is refused; PHASE_02 / PHASE_03 tables: no hard delete,
#      append-only evidence, guard triggers (03.7: REV-0324), the PHASE_03 runtime commands as the app role
#      PHASE_04 (04.2): no hard delete, append-only observation corrections, draft-only BOM / OPC children,
#      guard triggers not disableable by the app role; 04.7: the 0042-0045 objects (matrix v4.0 rows, the
#      0043 / 0044 guard functions, the 0045 column-map table) and the PHASE_04 runtime as the app role
#      (Rahkaran item import, BOM / OPC approval, time study observations, BOM dry-run job, job_status)
#      PHASE_05 (05.2): no hard delete, append-only ledger / violations / committed rows, draft / open children
#      keep DELETE, guards and the committed-allocation exclusion not removable by the app role; 05.7: the
#      0049 / 0050 objects (matrix v5.0 rows, input signals append-only, repair needs no hard delete) and the
#      PHASE_05 runtime as the app role (solver run, approval, apply, absence, downtime, input consumer,
#      run_capacity_solves, job_status); PHASE_06 (06.2): no hard delete, append-only ledgers / raw cells, the
#      0054 matrix v6.0 rows migration-only (withheld / cross-duty grants refused), no v6.0 role assigned;
#      06.7: the 0058 tables (input signals append-only, input needs no hard delete), the 0058 / 0059 guards not
#      removable, and the PHASE_06 runtime as the app role (seed_phase06, job_status, outbox_status);
#      PHASE_08 (08.2, work-ahead): no hard delete, append-only evidence, case history written by the database only,
#      the case / CAPA / permit path as the app role; 08.2b: the same for inspection, decision, release and return
#      PHASE_09 (09.2 part A, work-ahead): no hard delete, guards not removable, the match / reopen / cancel path as
#      the app role; 09.2 part B1: the stock ledger append-only, no balance written directly, receipt, move and count as the
#      app role; 09.2 part B2: return outcomes and closeouts append-only, picks, departures and returns as the app role
#   4. as the READONLY role: SELECT works, writes are refused
#   5. always drop the database and the roles (trap)
#
# The connection is the existing admin/test login from the libpq environment (PGHOST/PGPORT/PGUSER/
# PGPASSWORD or ~/.pgpass) - it is not changed and its password is never printed. The checked roles never
# log in: the admin session switches to them with the `role` setting, so no password is generated, stored
# or logged. Privilege checks use the current role exactly as for a login of that role.
#
# Usage: ops/db/roles_check.sh <output-dir>      (writes roles_check.json; human log on stdout)
# Env:   PG_BIN, PYTHON (default: repo .venv python), ROLES_DB (default test_aleekhan_roles_check; another
#        name must start with it, because the script drops this database, REV-1953)
set -uo pipefail

OUT="${1:?usage: roles_check.sh <output-dir>}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PSQL="${PG_BIN:+$PG_BIN/}psql"
DB="${ROLES_DB:-test_aleekhan_roles_check}"
case "$DB" in *[!a-z0-9_]*|"") echo "ROLES_DB must match [a-z0-9_]+" >&2; exit 2 ;; esac
case "$DB" in test_aleekhan_roles_check*) ;; *) echo "ROLES_DB must start with test_aleekhan_roles_check (it is dropped)" >&2; exit 2 ;; esac
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/Scripts/python.exe" ]; then PYTHON="$ROOT/.venv/Scripts/python.exe"; else PYTHON="$ROOT/.venv/bin/python"; fi
fi
for v in PGHOST PGPORT PGUSER; do
  if [ -z "${!v:-}" ]; then echo "missing libpq env $v (load the test DB env first)" >&2; exit 2; fi
done

SUFFIX="$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
OWNER="aleekhan_rc_owner_$SUFFIX"
APP="aleekhan_rc_app_$SUFFIX"
RO="aleekhan_rc_ro_$SUFFIX"
PASS=0
FAIL=0
RESULTS=()

# psql on Windows writes CRLF; strip CR so values compare equal (pipefail keeps psql's exit status)
admin() { "$PSQL" -X -v ON_ERROR_STOP=1 -qAt "$@" | tr -d '\015'; }

cleanup() {
  echo "== cleanup: drop $DB and roles *_$SUFFIX"
  admin -d postgres -c "DROP DATABASE IF EXISTS $DB WITH (FORCE)" >/dev/null 2>&1 || echo "WARN: drop database failed" >&2
  for r in "$APP" "$RO" "$OWNER"; do
    admin -d postgres -c "DROP ROLE IF EXISTS $r" >/dev/null 2>&1 || echo "WARN: drop role failed" >&2
  done
}
trap cleanup EXIT

record() {  # name outcome detail
  if [ "$2" = PASS ]; then PASS=$((PASS + 1)); else FAIL=$((FAIL + 1)); fi
  printf '%-4s %s%s\n' "$2" "$1" "${3:+  ($3)}"
  RESULTS+=("{\"check\": \"$1\", \"result\": \"$2\"}")
}

as_role() {  # role sql -> rc, stderr in $ERR
  local role="$1" sql="$2" errf
  errf="$(mktemp)"
  PGOPTIONS="-c role=$role" "$PSQL" -X -v ON_ERROR_STOP=1 -qAt -d "$DB" -c "$sql" >/dev/null 2>"$errf"
  local rc=$?
  ERR="$(head -n1 "$errf" | sed -E 's/^psql:[^E]*//')"
  rm -f "$errf"
  return $rc
}

expect_ok() {  # name role sql
  if as_role "$2" "$3"; then record "$1" PASS; else record "$1" FAIL "unexpected error: $ERR"; fi
}

expect_refused() {  # name role sql rule - refused by a DB guard naming <rule> (not by a missing privilege)
  if as_role "$2" "$3"; then
    record "$1" FAIL "statement was ALLOWED"
  elif printf '%s' "$ERR" | grep -q -e "$4"; then
    record "$1" PASS "$4"
  else
    record "$1" FAIL "failed for another reason: $ERR"
  fi
}

expect_denied() {  # name role sql
  if as_role "$2" "$3"; then
    record "$1" FAIL "statement was ALLOWED"
  elif printf '%s' "$ERR" | grep -q -E 'permission denied|must be owner|read-only transaction|must be superuser'; then
    record "$1" PASS "$ERR"
  else
    record "$1" FAIL "failed for another reason: $ERR"
  fi
}

echo "== server: $(admin -d postgres -c 'SHOW server_version')"
echo "== throw-away database $DB, roles owner/app/ro with suffix $SUFFIX (NOLOGIN, no password)"
admin -d postgres -c "DROP DATABASE IF EXISTS $DB WITH (FORCE)" >/dev/null || exit 1
admin -d postgres -c "CREATE DATABASE $DB ENCODING 'UTF8' TEMPLATE template0" >/dev/null || exit 1
admin -d postgres -v db="$DB" -v owner="$OWNER" -v app="$APP" -v ro="$RO" -f "$ROOT/ops/db/roles.sql" >/dev/null || exit 1

echo "== migrate as the owner role"
(
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$OWNER" ALEEKHAN_ENV=test \
    "$PYTHON" manage.py migrate --noinput >/dev/null
) || { echo "FAIL: migrate as owner role" >&2; exit 1; }
admin -d "$DB" -v app="$APP" -v ro="$RO" -c "SET ROLE $OWNER" -f "$ROOT/ops/db/grants.sql" >/dev/null || exit 1
tables_not_owned="$(admin -d "$DB" -c "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tableowner <> '$OWNER'")"
if [ "$tables_not_owned" = "0" ]; then record "all tables owned by the owner role" PASS; else record "all tables owned by the owner role" FAIL "$tables_not_owned not owned"; fi

AUDIT_INSERT="INSERT INTO platform_audit_event (id, occurred_at, actor_type, action, outcome, resource_type, resource_id, scope, reason) VALUES (gen_random_uuid(), now(), 'SYSTEM', 'platform.ops.roles_check', 'SUCCESS', 'platform.synthetic', 'roles-check', '{}', '')"

echo "== app role: allowed runtime path"
expect_ok "app: INSERT audit row" "$APP" "$AUDIT_INSERT"
expect_ok "app: SELECT audit" "$APP" "SELECT count(*) FROM platform_audit_event"
expect_ok "app: UPDATE integration source (DML)" "$APP" "UPDATE platform_integration_source SET name_fa = name_fa WHERE false"
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.uow import unit_of_work
with unit_of_work(RequestContext(Actor.system())) as uow:
    uow.audit(action='platform.ops.roles_check', resource_type='platform.synthetic', resource_id='roles-check')
    # 01.6: the event catalogue refuses unknown types; ALEEKHAN_ENV test/dev accept only the synthetic namespace
    uow.emit(event_type='platform.synthetic.roles_checked', aggregate_type='platform.synthetic',
             aggregate_id='roles-check', aggregate_version=1, payload={'note': 'synthetic'})
" >/dev/null 2>&1
); then record "app: unit of work (audit + outbox) via Django" PASS; else record "app: unit of work (audit + outbox) via Django" FAIL; fi
if (cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py outbox_status --json >/dev/null 2>&1); then
  record "app: manage.py outbox_status" PASS
else
  record "app: manage.py outbox_status" FAIL
fi

# PHASE_01 / 01.3: the app role can verify the audit hash chain and record the integrity run
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
import sys
from platform_core.engine.audit_chain import verify_chain
sys.exit(0 if verify_chain().status == 'OK' else 1)
" >/dev/null 2>&1
); then record "app: audit hash chain verified + integrity run recorded (01.3)" PASS; else record "app: audit hash chain verified + integrity run recorded (01.3)" FAIL; fi

echo "== app role: audit bypass and DDL must be refused"
expect_denied "app: DELETE audit rows" "$APP" "DELETE FROM platform_audit_event"
expect_denied "app: UPDATE audit rows" "$APP" "UPDATE platform_audit_event SET reason = 'x'"
expect_denied "app: TRUNCATE audit" "$APP" "TRUNCATE platform_audit_event"
expect_denied "app: DISABLE audit trigger" "$APP" "ALTER TABLE platform_audit_event DISABLE TRIGGER trg_audit_event_append_only"
expect_denied "app: DISABLE TRIGGER ALL" "$APP" "ALTER TABLE platform_audit_event DISABLE TRIGGER ALL"
expect_denied "app: DROP audit trigger" "$APP" "DROP TRIGGER trg_audit_event_append_only ON platform_audit_event"
expect_denied "app: session_replication_role=replica (skips triggers)" "$APP" "SET session_replication_role = replica"
expect_denied "app: DELETE compensation rows" "$APP" "DELETE FROM platform_compensation_record"
expect_denied "app: write django_migrations" "$APP" "INSERT INTO django_migrations (app, name, applied) VALUES ('x', 'y', now())"
expect_denied "app: CREATE TABLE" "$APP" "CREATE TABLE rc_probe (id int)"
expect_denied "app: CREATE FUNCTION" "$APP" "CREATE FUNCTION rc_probe() RETURNS int LANGUAGE sql AS 'SELECT 1'"
expect_denied "app: DROP TABLE" "$APP" "DROP TABLE platform_outbox_event"
expect_denied "app: ALTER TABLE ADD COLUMN" "$APP" "ALTER TABLE platform_outbox_event ADD COLUMN rc_probe int"

echo "== app role: PHASE_01 tables (01.2)"
SYN_NAME="convert_from(decode('d988d8a7d8add8af20d8b3d8a7d8aed8aadaafdb8c2028d985d8addb8cd8b720d8a2d8b2d985d8a7db8cd8b4db8c20e2809420d8afd8a7d8afd98720d8b3d8a7d8aed8aadaafdb8c29', 'hex'), 'UTF8')"
expect_ok "app: INSERT synthetic org unit (tree trigger reads parameter; history via SECURITY DEFINER)" "$APP"   "INSERT INTO platform_org_unit (id, code, name_fa, unit_type_code, provenance) VALUES (gen_random_uuid(), 'rc_unit', $SYN_NAME, 'COMPANY', 'SEED_SYNTHETIC')"
expect_ok "app: SELECT permission catalogue" "$APP" "SELECT count(*) FROM platform_permission"
expect_denied "app: INSERT permission (catalogue is migration-only)" "$APP" "INSERT INTO platform_permission (action, module, description_fa, mfa_step_up, business_approval, maker_checker, matrix_version, decision_id) VALUES ('platform.rc.probe', 'rc', 'x', false, false, false, '1.0', 'DEC-049')"
expect_denied "app: UPDATE permission flags" "$APP" "UPDATE platform_permission SET business_approval = false"
expect_denied "app: INSERT upload type" "$APP" "INSERT INTO platform_upload_type (extension, media_type, label_fa, content_check, decision_id) VALUES ('rcx', 'application/x-rc', 'x', 'PDF', 'DEC-053')"
expect_denied "app: UPDATE protected job type" "$APP" "UPDATE platform_job_definition SET protected = false"
expect_denied "app: DELETE user" "$APP" "DELETE FROM platform_user"
expect_denied "app: DELETE role assignment" "$APP" "DELETE FROM platform_role_assignment"
expect_denied "app: DELETE org unit" "$APP" "DELETE FROM platform_org_unit"
expect_denied "app: DELETE document revision" "$APP" "DELETE FROM platform_document_revision"
expect_denied "app: UPDATE password history" "$APP" "UPDATE platform_password_history SET password_hash = password_hash"
expect_denied "app: DELETE password history" "$APP" "DELETE FROM platform_password_history"
expect_denied "app: UPDATE login attempt" "$APP" "UPDATE platform_login_attempt SET outcome = 'OK'"
expect_denied "app: INSERT org unit history directly" "$APP" "INSERT INTO platform_org_unit_history (unit_id, unit_row_version, valid_from, code, name_fa, unit_type_code, status) SELECT id, 99, now(), code, name_fa, unit_type_code, status FROM platform_org_unit"
expect_denied "app: UPDATE org unit history" "$APP" "UPDATE platform_org_unit_history SET valid_to = now()"
expect_denied "app: DISABLE TECHNICAL/BA guard trigger" "$APP" "ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard"
expect_denied "app: DISABLE org tree trigger" "$APP" "ALTER TABLE platform_org_unit DISABLE TRIGGER trg_org_unit_tree_guard"
expect_denied "app: DROP exclusion constraint" "$APP" "ALTER TABLE platform_position_assignment DROP CONSTRAINT ex_position_assignment_one_primary"
expect_denied "app: TRUNCATE login attempts" "$APP" "TRUNCATE platform_login_attempt"
hist="$(admin -d "$DB" -c "SELECT count(*) FROM platform_org_unit_history h JOIN platform_org_unit u ON u.id = h.unit_id WHERE u.code = 'rc_unit'")"
if [ "$hist" = "1" ]; then record "history row written by trigger for the app role's insert" PASS; else record "history row written by trigger for the app role's insert" FAIL "found $hist"; fi

echo "== app role: PHASE_02 tables (02.2)"
expect_ok "app: SELECT serial counter" "$APP" "SELECT next_value FROM identity_serial_counter"
expect_ok "app: UPDATE serial counter (allocation step)" "$APP" "UPDATE identity_serial_counter SET next_value = next_value WHERE false"
expect_ok "app: INSERT external reference type (steward-extensible, DEC-058)" "$APP" "INSERT INTO identity_external_ref_type (key, label_fa, status, decision_id, provenance) SELECT 'rc_probe_type', 'x', 'ACTIVE', '', 'SYS' WHERE false"
expect_denied "app: INSERT serial counter (seed is migration-only)" "$APP" "INSERT INTO identity_serial_counter (id, namespace_key, start_value, next_value, legacy_max_exclusive, number_pattern, decision_id) SELECT gen_random_uuid(), 'factory_serial', 1, 1, 0, '^[1-9][0-9]*\$', 'DEC-006' WHERE false"
expect_denied "app: DELETE serial counter" "$APP" "DELETE FROM identity_serial_counter"
expect_denied "app: DELETE serial" "$APP" "DELETE FROM identity_serial"
expect_denied "app: UPDATE serial snapshot" "$APP" "UPDATE identity_serial_snapshot SET snapshot = snapshot"
expect_denied "app: DELETE serial snapshot" "$APP" "DELETE FROM identity_serial_snapshot"
expect_denied "app: UPDATE order version" "$APP" "UPDATE commercial_customer_order_version SET image = image"
expect_denied "app: DELETE order line" "$APP" "DELETE FROM commercial_customer_order_line"
expect_denied "app: DELETE product code" "$APP" "DELETE FROM identity_product_code"
expect_denied "app: INSERT unit of measure (catalogue)" "$APP" "INSERT INTO identity_unit_of_measure (code, label_fa, decision_id, provenance) SELECT 'RC', 'x', 'DEC-058', 'SYS' WHERE false"
expect_denied "app: INSERT order type (catalogue)" "$APP" "INSERT INTO commercial_order_type (code, label_fa, sort_order, status, decision_id, provenance) SELECT 'rc_probe', 'x', 1, 'ACTIVE', 'DEC-058', 'SYS' WHERE false"
expect_denied "app: DISABLE gapless counter trigger" "$APP" "ALTER TABLE identity_serial_counter DISABLE TRIGGER trg_identity_serial_counter_gapless"
expect_denied "app: DISABLE serial guard trigger" "$APP" "ALTER TABLE identity_serial DISABLE TRIGGER trg_identity_serial_guard"
# PHASE_02 / 02.4 (migration 0025): technical numbers CU-/SO-/CR-<jalali year>-<n> - the app draws numbers
# (upsert +1), never resets, rewinds, deletes or truncates a counter (guard trigger + grants.sql)
NUMBER_UPSERT="INSERT INTO platform_number_counter AS c (kind, jalali_year, last_value) VALUES ('order', 1999, 1) ON CONFLICT (kind, jalali_year) DO UPDATE SET last_value = c.last_value + 1"
expect_ok "app: draw a technical number (insert year row)" "$APP" "$NUMBER_UPSERT"
expect_ok "app: draw the next technical number (+1)" "$APP" "$NUMBER_UPSERT"
expect_refused "app: reset a number counter" "$APP" "UPDATE platform_number_counter SET last_value = 1" ck_number_counter_forward_only
expect_refused "app: move a number counter by more than one" "$APP" "UPDATE platform_number_counter SET last_value = last_value + 5" ck_number_counter_forward_only
expect_refused "app: insert a counter row above 1" "$APP" "INSERT INTO platform_number_counter (kind, jalali_year, last_value) VALUES ('customer', 1998, 500)" ck_number_counter_starts_at_one
expect_denied "app: DELETE number counter" "$APP" "DELETE FROM platform_number_counter"
expect_denied "app: TRUNCATE number counter" "$APP" "TRUNCATE platform_number_counter"
expect_denied "app: DISABLE number counter guard" "$APP" "ALTER TABLE platform_number_counter DISABLE TRIGGER trg_platform_number_counter_guard"
for seq in identity_customer_no_seq commercial_order_no_seq commercial_change_request_no_seq; do
  gone="$(admin -d "$DB" -c "SELECT count(*) FROM pg_class WHERE relkind = 'S' AND relname = '$seq'")"
  if [ "$gone" = "0" ]; then record "0023 sequence $seq replaced by the counter (0025)" PASS; else record "0023 sequence $seq replaced by the counter (0025)" FAIL "still present"; fi
done
expect_denied "app: DISABLE order guard trigger" "$APP" "ALTER TABLE commercial_customer_order DISABLE TRIGGER trg_commercial_customer_order_guard"
seeded="$(admin -d "$DB" -c "SELECT start_value || '/' || next_value FROM identity_serial_counter WHERE namespace_key = 'factory_serial'")"
if [ "$seeded" = "63001/63001" ]; then record "serial counter seeded at 63001 (DEC-006)" PASS; else record "serial counter seeded at 63001 (DEC-006)" FAIL "found $seeded"; fi

echo "== app role: PHASE_03 tables (03.2 grants, checked in 03.7 - REV-0324)"
# grants.sql "PHASE_03 / 03.2": no hard delete of any Engineering / toolroom row, append-only evidence never
# updated or deleted. Every table is probed explicitly as the app role (refused by the missing privilege,
# before any trigger runs).
P03_NO_DELETE="engineering_dxf_artifact engineering_dxf_extraction_run engineering_die_candidate engineering_die
  engineering_die_revision engineering_die_compatibility engineering_die_code_rule_revision engineering_die_code
  engineering_die_tracker_entry engineering_die_tracker_link engineering_cliche engineering_cliche_revision
  engineering_cliche_conflict engineering_jig engineering_jig_revision engineering_skiving_plan
  engineering_skiving_revision engineering_change_request engineering_technical_package
  engineering_tool_fabrication_request toolroom_location toolroom_tool_instance"
P03_APPEND_ONLY="engineering_cliche_conflict_variant supply_fabrication_follow_up supply_supplier_promise
  toolroom_tool_receipt toolroom_tool_movement toolroom_tool_inspection commercial_cliche_artwork_approval"
for t in $P03_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P03_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
expect_ok "app: SELECT PHASE_03 tables" "$APP" "SELECT (SELECT count(*) FROM engineering_die) + (SELECT count(*) FROM engineering_dxf_extraction_run) + (SELECT count(*) FROM toolroom_tool_movement) + (SELECT count(*) FROM engineering_tool_location_projection)"
expect_ok "app: UPDATE engineering die (DML through the engine)" "$APP" "UPDATE engineering_die SET die_name = die_name WHERE false"
expect_ok "app: UPDATE tool location projection (outbox consumer read model, REV-0337)" "$APP" "UPDATE engineering_tool_location_projection SET copies_total = copies_total WHERE false"
expect_denied "app: TRUNCATE toolroom movements" "$APP" "TRUNCATE toolroom_tool_movement"
expect_denied "app: DISABLE die-code guard trigger" "$APP" "ALTER TABLE engineering_die_code DISABLE TRIGGER trg_engineering_die_code_guard"
expect_denied "app: DISABLE DXF attempt guard (0038)" "$APP" "ALTER TABLE engineering_dxf_extraction_run DISABLE TRIGGER trg_engineering_dxf_run_attempt_guard"
expect_denied "app: DISABLE movement append-only trigger" "$APP" "ALTER TABLE toolroom_tool_movement DISABLE TRIGGER trg_toolroom_tool_movement_append_only"
expect_denied "app: DROP die-code no-delete trigger" "$APP" "DROP TRIGGER trg_engineering_die_code_no_delete ON engineering_die_code"
# consistency: every PHASE_03 table guarded by a no-delete / append-only trigger has DELETE revoked from the app
# role, and every append-only one also UPDATE (grants.sql and the 0031 triggers say the same thing)
gap="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(engineering|toolroom|supply)_|^commercial_cliche_artwork' AND c.relname !~ '^supply_(supplier|purchase_requisition|order|order_line|eta_revision|requirement_run|requirement_row)$' AND c.relname !~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet)$' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap" ]; then record "PHASE_03 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_03 guarded tables: privileges revoked" FAIL "$gap"; fi
n03="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(engineering|toolroom|supply)_|^commercial_cliche_artwork' AND c.relname !~ '^supply_(supplier|purchase_requisition|order|order_line|eta_revision|requirement_run|requirement_row)$' AND c.relname !~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet)$' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected03=$(( $(echo $P03_NO_DELETE | wc -w) + $(echo $P03_APPEND_ONLY | wc -w) ))
if [ "$n03" = "$expected03" ]; then record "PHASE_03 guarded tables = the probed lists ($n03)" PASS; else record "PHASE_03 guarded tables = the probed lists" FAIL "triggers on $n03, probed $expected03"; fi
echo "== app role: PHASE_04 tables (04.2 grants)"
# grants.sql "PHASE_04 / 04.2": no hard delete of any material master / catalogue / revision / import / study /
# observation / standard / policy / production sheet row; observation corrections are append-only. Children of a
# BOM / OPC revision keep DELETE (0040: only while the revision is DRAFT, checked below on an empty table).
P04_NO_DELETE="material_uom material_uom_conversion material_item material_alias engineering_material_role
  engineering_colour engineering_finish engineering_print_type engineering_waste_rule engineering_waste_rule_revision
  engineering_bom_import engineering_bom_revision engineering_resource_class engineering_operation_template
  engineering_opc_revision engineering_time_policy engineering_time_study engineering_time_observation
  engineering_time_standard engineering_production_sheet engineering_bom_import_column_map"
P04_APPEND_ONLY="engineering_time_observation_correction"
P04_CHILDREN="engineering_bom_node engineering_bom_line engineering_opc_operation engineering_opc_dependency
  engineering_opc_resource_requirement"
for t in $P04_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P04_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
for t in $P04_CHILDREN; do
  expect_ok "app: DELETE $t (draft children, trigger-guarded)" "$APP" "DELETE FROM $t WHERE false"
done
expect_ok "app: SELECT PHASE_04 tables" "$APP" "SELECT (SELECT count(*) FROM engineering_bom_line) + (SELECT count(*) FROM engineering_opc_dependency) + (SELECT count(*) FROM engineering_time_observation) + (SELECT count(*) FROM material_item)"
expect_ok "app: UPDATE time observation exclusion (DML through the engine)" "$APP" "UPDATE engineering_time_observation SET exclusion = exclusion WHERE false"
expect_denied "app: TRUNCATE time observations" "$APP" "TRUNCATE engineering_time_observation"
expect_denied "app: DISABLE OPC acyclic guard" "$APP" "ALTER TABLE engineering_opc_dependency DISABLE TRIGGER trg_engineering_opc_dependency_guard"
expect_denied "app: DISABLE observation frozen trigger" "$APP" "ALTER TABLE engineering_time_observation DISABLE TRIGGER trg_engineering_time_observation_d_frozen"
expect_denied "app: DROP BOM line draft-only trigger" "$APP" "DROP TRIGGER trg_engineering_bom_line_e_draft_only ON engineering_bom_line"
expect_refused "owner: a seeded material role is never hard-deleted (no-delete trigger)" "$OWNER" "DELETE FROM engineering_material_role WHERE code = 'THREAD'" "append-only"
# consistency: every PHASE_04 table with a no-delete / append-only trigger has DELETE (and UPDATE on append-only)
# revoked from the app role, and the probed lists equal the guarded tables
gap04="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND (c.relname ~ '^material_' OR c.relname ~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet)$') AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap04" ]; then record "PHASE_04 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_04 guarded tables: privileges revoked" FAIL "$gap04"; fi
n04="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND (c.relname ~ '^material_' OR c.relname ~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet)$') AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected04=$(( $(echo $P04_NO_DELETE | wc -w) + $(echo $P04_APPEND_ONLY | wc -w) ))
if [ "$n04" = "$expected04" ]; then record "PHASE_04 guarded tables = the probed lists ($n04)" PASS; else record "PHASE_04 guarded tables = the probed lists" FAIL "triggers on $n04, probed $expected04"; fi
nd04="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND g.tgname ~ '_e_draft_only\$' AND c.relname ~ '^engineering_'")"
if [ "$nd04" = "$(echo $P04_CHILDREN | wc -w)" ]; then record "PHASE_04 draft-only children = the probed list ($nd04)" PASS; else record "PHASE_04 draft-only children" FAIL "found $nd04"; fi
echo "== app role: PHASE_04 objects of 0042-0045 (04.7)"
# 0042 matrix v4.0: the catalogue and its grants are migration-only; 0043 / 0044 guard functions and the 0045
# column-map triggers are owned by the schema owner and cannot be replaced, disabled or dropped at runtime
expect_refused "app: grant the v4.0 publish to planning_officer (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'engineering.time_standard.publish', 'GLOBAL', '' FROM platform_role r WHERE r.code = 'planning_officer'" ck_role_permission_draft_only
expect_denied "app: UPDATE permission MFA flag (v4.0 publish)" "$APP" "UPDATE platform_permission SET mfa_step_up = false WHERE action = 'engineering.time_standard.publish'"
# 0062 matrix v6.3 (DEC-011 item 5): planning publishes - the publish is held by planning_manager only and the app
# role cannot give it back to production_manager (ACTIVE role: new matrix version only)
expect_refused "app: grant the v6.3 publish back to production_manager (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'engineering.time_standard.publish', 'SCOPE', '' FROM platform_role r WHERE r.code = 'production_manager'" ck_role_permission_draft_only
hp63="$(admin -d "$DB" -c "SELECT coalesce(string_agg(r.code, ',' ORDER BY r.code), '') FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id WHERE rp.permission_action = 'engineering.time_standard.publish'")"
if [ "$hp63" = "planning_manager" ]; then record "0062 matrix v6.3: engineering.time_standard.publish held by planning_manager only" PASS; else record "0062 matrix v6.3 publish holder" FAIL "holders $hp63"; fi
expect_denied "app: replace the 0044 package guard function" "$APP" "CREATE OR REPLACE FUNCTION engineering_package_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: replace the 0044 production sheet guard function" "$APP" "CREATE OR REPLACE FUNCTION phase04_production_sheet_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: DISABLE package guard (0043 / 0044 release pins)" "$APP" "ALTER TABLE engineering_technical_package DISABLE TRIGGER trg_engineering_technical_package_guard"
expect_denied "app: DISABLE production sheet guard (0044)" "$APP" "ALTER TABLE engineering_production_sheet DISABLE TRIGGER trg_engineering_production_sheet_guard"
expect_denied "app: DISABLE column-map terminal trigger (0045)" "$APP" "ALTER TABLE engineering_bom_import_column_map DISABLE TRIGGER trg_engineering_bom_import_column_map_a_terminal"
expect_denied "app: DROP column-map immutable trigger (0045)" "$APP" "DROP TRIGGER trg_engineering_bom_import_column_map_b_immutable ON engineering_bom_import_column_map"
expect_denied "app: TRUNCATE column maps (0045)" "$APP" "TRUNCATE engineering_bom_import_column_map"
expect_denied "app: DROP the read-only source CHECK" "$APP" "ALTER TABLE platform_integration_source DROP CONSTRAINT ck_integration_source_read_only"
expect_refused "owner: a Rahkaran source is READ_ONLY (CHECK)" "$OWNER" "UPDATE platform_integration_source SET direction = 'READ_WRITE' WHERE code = 'rahkaran_item_list_xlsx'" ck_integration_source_read_only
# the PHASE_04 runtime under least privilege: Rahkaran item import (apply), BOM + OPC approval, time study
# observations + correction, BOM dry-run job (column map), all as the app role on the throw-away DB
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
import tempfile
from pathlib import Path
from platform_core.devtools.phase04_engine import seed_phase04
with tempfile.TemporaryDirectory() as tmp:
    counts = seed_phase04(Path(tmp), label='roles')
assert counts == {'items_created': 3, 'bom_imports_staged': 0, 'column_maps': 1}, counts
" >/dev/null 2>"$OUT/app_phase04_runtime.err"
); then record "app: Rahkaran item import + BOM / OPC approval + observations + BOM dry-run job (04.7) as the app role" PASS; else record "app: PHASE_04 runtime as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase04_runtime.err" | tail -n1 | cut -c1-200)"; fi
# the PHASE_03 runtime commands work under least privilege (synthetic tracker + DXF run, throw-away DB)
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
import tempfile
from pathlib import Path
from platform_core.devtools.phase02_engine import holder
from platform_core.devtools.phase03_drawings import dxf_revision, loader_for, synthetic_drawing
from platform_core.devtools.phase03_workbooks import RegisterRow, sha, write_tracker
from platform_core.engineering import dxf, dxf_jobs, tracker_import
with tempfile.TemporaryDirectory() as tmp:
    p = write_tracker(Path(tmp) / 'roles-check-tracker.xlsx', [RegisterRow('0001', 'roles check', code='99999100010101', formula=True)])
    assert tracker_import.import_tracker_workbook(p, expected_sha256=sha(p)).status == 'APPLIED'
engo = holder('engineering_officer')
data = synthetic_drawing(2)
art = dxf.register_dxf_artifact(engo.caller, document_revision_id=dxf_revision(engo.user, data).pk, purpose='DIE', loader=loader_for(data))[0]
dxf.start_extraction(engo.caller, art.pk)
assert dxf_jobs.run_queued(loader=loader_for(data)).succeeded == 1
" >/dev/null 2>"$OUT/app_phase03_runtime.err"
); then record "app: tracker import + DXF extraction run (job, candidates, audit, outbox) as the app role" PASS; else record "app: tracker import + DXF extraction run as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase03_runtime.err" | tail -n1 | cut -c1-200)"; fi
# REV-0371: the PHASE_01 workflow lifecycle (step completion + cancel) as the app role. The definition is a
# reviewed catalogue (INSERT revoked from the app role), so the synthetic one is created by the admin first.
(cd "$ROOT/backend" && PGDATABASE="$DB" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from platform_core.workflow.models import WorkflowDefinition
if not WorkflowDefinition.objects.filter(key='syn_roles_flow').exists():
    d = WorkflowDefinition.objects.create(key='syn_roles_flow', version=1, name_fa='گردش ساختگی', steps=[{'key': 'draft'}, {'key': 'review'}], status='DRAFT')
    WorkflowDefinition.objects.filter(pk=d.pk).update(status='ACTIVE')
" >/dev/null 2>"$OUT/app_workflow_setup.err")
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.engine.context import Actor, RequestContext
from platform_core.workflow import instances
starter = person()
ctx = RequestContext(Actor.user(starter.pk))
a = instances.start_instance(ctx, definition_key='syn_roles_flow', subject_type='syn_subject', subject_id='roles-a', first_step='draft')
assert instances.complete_step(ctx, a.pk, step='draft', next_step='review').current_step == 'review'
assert instances.complete_step(ctx, a.pk, step='review', next_step=None).status == 'COMPLETED'
b = instances.start_instance(ctx, definition_key='syn_roles_flow', subject_type='syn_subject', subject_id='roles-b', first_step='draft')
mgr = person()
give_role(mgr, 'unit_manager')
assert instances.request_cancel(caller(mgr), b.pk, reason='roles check').status in ('CANCEL_REQUESTED', 'COMPENSATING', 'CANCELLED')
" >/dev/null 2>"$OUT/app_workflow_runtime.err"
); then record "app: workflow step completion + cancel (REV-0371) as the app role" PASS; else record "app: workflow step completion + cancel as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_workflow_runtime.err" | tail -n1 | cut -c1-200)"; fi
# run_housekeeping: the PHASE_01 job lifecycle (start / finish) as the app role - the 03.7 jobs._lock fix
for cmd in "run_dxf_extractions --status" "run_outbox_dispatcher --drain" "job_status --json" "run_housekeeping audit_integrity_check"; do
  # shellcheck disable=SC2086
  if (cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py $cmd >/dev/null 2>&1); then
    record "app: manage.py $cmd" PASS
  else
    record "app: manage.py $cmd" FAIL
  fi
done

echo "== app role: PHASE_05 tables (05.2 grants)"
# grants.sql "PHASE_05 / 05.2": no hard delete of any master / revision / run / version / commitment row; the
# consumption ledger, violations and committed instances / allocations are append-only. Children of a DRAFT
# calendar revision / program version and of a PROPOSED transfer keep DELETE (0047 triggers, empty tables here).
P05_NO_DELETE="resource_line resource_calendar resource_calendar_revision workforce_member workforce_skill_validity
  workforce_planned_absence workforce_shift_assignment maintenance_machine maintenance_downtime planning_program
  planning_program_version planning_capacity_scenario planning_estimate planning_scenario_run
  planning_resource_transfer planning_schedule_version planning_commitment planning_fasttrack_request
  planning_repair_need"
P05_APPEND_ONLY="planning_forecast_consumption planning_constraint_violation planning_operation_instance
  planning_committed_allocation planning_input_signal"
P05_CHILDREN="resource_calendar_shift resource_calendar_break resource_calendar_week_day resource_calendar_rotation_day
  resource_calendar_exception planning_forecast_line planning_scenario_order_line"
for t in $P05_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P05_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
for t in $P05_CHILDREN planning_resource_transfer_member planning_resource_transfer_machine; do
  expect_ok "app: DELETE $t (draft / open children, trigger-guarded)" "$APP" "DELETE FROM $t WHERE false"
done
expect_ok "app: SELECT PHASE_05 tables + demand view" "$APP" "SELECT (SELECT count(*) FROM planning_scenario_run) + (SELECT count(*) FROM planning_committed_allocation) + (SELECT count(*) FROM workforce_member) + (SELECT count(*) FROM planning_demand_v)"
expect_denied "app: TRUNCATE committed allocations" "$APP" "TRUNCATE planning_committed_allocation"
expect_denied "app: DISABLE commitment guard" "$APP" "ALTER TABLE planning_commitment DISABLE TRIGGER USER"
expect_denied "app: DROP committed-allocation overlap exclusion" "$APP" "ALTER TABLE planning_committed_allocation DROP CONSTRAINT ex_planning_committed_allocation_overlap"
expect_denied "app: replace the 0047 schedule version guard function" "$APP" "CREATE OR REPLACE FUNCTION phase05_schedule_version_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: replace the 0047 allocation resource / machine slot check (REV-0521)" "$APP" "CREATE OR REPLACE FUNCTION phase05_allocation_resource_check(text, text, uuid, integer) RETURNS void LANGUAGE plpgsql AS 'BEGIN END'"
# the maintenance tables of PHASE_07 (07.2) are probed in their own section
P07_MAINTENANCE='^maintenance_(order|spare_part_need|instrument|calibration_record|calibration_certificate|posting)$'
gap05="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(planning|resource|workforce|maintenance)_' AND c.relname !~ '$P07_MAINTENANCE' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap05" ]; then record "PHASE_05 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_05 guarded tables: privileges revoked" FAIL "$gap05"; fi
n05="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(planning|resource|workforce|maintenance)_' AND c.relname !~ '$P07_MAINTENANCE' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected05=$(( $(echo $P05_NO_DELETE | wc -w) + $(echo $P05_APPEND_ONLY | wc -w) ))
if [ "$n05" = "$expected05" ]; then record "PHASE_05 guarded tables = the probed lists ($n05)" PASS; else record "PHASE_05 guarded tables = the probed lists" FAIL "triggers on $n05, probed $expected05"; fi
echo "== app role: PHASE_06 tables (06.2 grants)"
# grants.sql "PHASE_06 / 06.2": no hard delete of any warehouse / supply / import master or document; the stock
# ledger, receipts, raw source cells, snapshot lines, GAP allocations, ETA revisions and requirement runs / rows are
# append-only (0052 triggers). PHASE_06 supply_* tables are excluded from the PHASE_03 probe above.
P06_NO_DELETE="warehouse_location warehouse_material_lot warehouse_lot_balance warehouse_quality_hold
  warehouse_separation warehouse_separation_line warehouse_reservation warehouse_cycle_count
  warehouse_cycle_count_line warehouse_source_snapshot warehouse_gap_case supply_supplier
  supply_purchase_requisition supply_order supply_order_line integration_import_profile
  integration_import_profile_revision integration_reconciliation integration_reconciliation_finding
  warehouse_input_need"
# 06.7: + the 0058 tables (warehouse input signals append-only, input needs never deleted)
P06_APPEND_ONLY="warehouse_stock_ledger warehouse_receipt integration_source_cell warehouse_source_snapshot_line
  warehouse_gap_receipt_allocation supply_eta_revision supply_requirement_run supply_requirement_row
  warehouse_input_signal"
for t in $P06_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P06_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
expect_ok "app: SELECT PHASE_06 tables + received view" "$APP" "SELECT (SELECT count(*) FROM warehouse_stock_ledger) + (SELECT count(*) FROM warehouse_lot_balance) + (SELECT count(*) FROM supply_order_line_received_v)"
expect_denied "app: TRUNCATE stock ledger" "$APP" "TRUNCATE warehouse_stock_ledger"
expect_denied "app: DISABLE balance ledger-only guard" "$APP" "ALTER TABLE warehouse_lot_balance DISABLE TRIGGER USER"
expect_denied "app: replace the 0052 ledger post function" "$APP" "CREATE OR REPLACE FUNCTION phase06_ledger_post() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
P06_RE="^(warehouse_|integration_(import_profile|import_profile_revision|source_cell|reconciliation|reconciliation_finding)$|supply_(supplier|purchase_requisition|order|order_line|eta_revision|requirement_run|requirement_row)$)"
gap06="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P06_RE' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap06" ]; then record "PHASE_06 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_06 guarded tables: privileges revoked" FAIL "$gap06"; fi
n06="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P06_RE' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected06=$(( $(echo $P06_NO_DELETE | wc -w) + $(echo $P06_APPEND_ONLY | wc -w) ))
if [ "$n06" = "$expected06" ]; then record "PHASE_06 guarded tables = the probed lists ($n06)" PASS; else record "PHASE_06 guarded tables = the probed lists" FAIL "triggers on $n06, probed $expected06"; fi
echo "== app role: PHASE_08 tables (08.2 grants, work-ahead)"
# grants.sql "PHASE_08 / 08.2": no hard delete of a master, revision, case, action, report or permit; evidence, checks
# and approvals append-only; the case history is written only by its SECURITY DEFINER trigger. The rows of a DRAFT
# revision and the defects of an OPEN case keep DELETE (triggers).
P08_NO_DELETE="quality_grade quality_defect quality_sample_plan quality_sample_plan_revision quality_spec
  quality_spec_revision quality_ncr quality_capa_action quality_defect_report quality_deviation_permit
  quality_inspection quality_release_record quality_product_hold quality_return_notice quality_return_reinspection
  quality_blocked_goods_disposition quality_lot_inspection"
P08_APPEND_ONLY="quality_ncr_transition quality_ncr_evidence quality_capa_check quality_defect_report_evidence
  quality_deviation_permit_approval quality_measurement quality_inspection_defect quality_grade_result
  quality_disposition quality_disposition_line quality_disposition_reversal quality_deviation_permit_use
  quality_return_notice_record quality_return_disposition quality_return_disposition_part quality_product_evidence
  quality_lot_measurement quality_lot_defect quality_lot_evidence"
for t in $P08_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P08_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
expect_denied "app: INSERT a case history row directly" "$APP" "INSERT INTO quality_ncr_transition (ncr_id, to_state, actor_id) VALUES (gen_random_uuid(), 'OPEN', gen_random_uuid())"
expect_denied "app: DISABLE the case guard" "$APP" "ALTER TABLE quality_ncr DISABLE TRIGGER USER"
expect_denied "app: replace the case guard function" "$APP" "CREATE OR REPLACE FUNCTION phase08_ncr_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: DROP the sampling range exclusion" "$APP" "ALTER TABLE quality_sample_plan_rule DROP CONSTRAINT ex_quality_sample_plan_rule_range"
expect_denied "app: TRUNCATE case evidence" "$APP" "TRUNCATE quality_ncr_evidence"
expect_denied "app: DISABLE the release record guard" "$APP" "ALTER TABLE quality_release_record DISABLE TRIGGER USER"
expect_denied "app: replace the release record guard function" "$APP" "CREATE OR REPLACE FUNCTION phase08_release_record_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: TRUNCATE release records" "$APP" "TRUNCATE quality_release_record CASCADE"
gap08="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname LIKE 'quality\_%' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap08" ]; then record "PHASE_08 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_08 guarded tables: privileges revoked" FAIL "$gap08"; fi
n08="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname LIKE 'quality\_%' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected08=$(( $(echo $P08_NO_DELETE | wc -w) + $(echo $P08_APPEND_ONLY | wc -w) ))
if [ "$n08" = "$expected08" ]; then record "PHASE_08 guarded tables = the probed lists ($n08)" PASS; else record "PHASE_08 guarded tables = the probed lists" FAIL "triggers on $n08, probed $expected08"; fi
# the whole case + CAPA + permit path runs as the app role (every trigger under least privilege)
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from platform_core.devtools.phase08_factories import seed_quality_core
with transaction.atomic():
    counts = seed_quality_core()
assert counts['closed_cases'] == 1 and counts['history_rows'] == 8 and counts['approved_permits'] == 1, counts
" >/dev/null 2>"$OUT/app_phase08_runtime.err"
); then record "app: PHASE_08 standard, case with a failed and an answering action, permit as the app role" PASS; else record "app: PHASE_08 rows as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase08_runtime.err" | tail -n1 | cut -c1-200)"; fi
# 08.3c: a lot is received into quarantine, inspected, decided and released (DEC-151) as the app role
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from platform_core.devtools.phase08_lot_factories import seed_lot_inspection
with transaction.atomic():
    done = seed_lot_inspection()
assert done == {'inspection': 'DECIDED', 'hold': 'RELEASED', 'lot': 'RELEASED'}, done
" >/dev/null 2>"$OUT/app_phase08_lots.err"
); then record "app: PHASE_08 inspection and release of a material lot as the app role" PASS; else record "app: PHASE_08 inspection of a lot as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase08_lots.err" | tail -n1 | cut -c1-200)"; fi
expect_denied "app: DISABLE the hold guard of DEC-151" "$APP" "ALTER TABLE warehouse_quality_hold DISABLE TRIGGER trg_warehouse_quality_hold_p08_inspected"
# 08.2b: inspection, decision with a permit, hold, blocked goods, wrong dispatch and reversal as the app role.
# The order line and its released package (test data of earlier phases) are made by the admin first: the factory
# of the package skips triggers, which the app role must never be able to do
goods08="$(cd "$ROOT/backend" && PGDATABASE="$DB" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -v 0 -c "
from django.db import transaction
from platform_core.devtools.phase08_product_factories import ordered_goods
with transaction.atomic():
    line, package = ordered_goods()
print('GOODS', line.pk, package.pk)
" 2>"$OUT/app_phase08_product_setup.err" | sed -n 's/^GOODS //p')"
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from platform_core.devtools.phase08_product_factories import seed_product_quality
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engineering.models import TechnicalPackage
from platform_core.quality.models import QualityGrade
line, package = '$goods08'.split()
ordered = (CustomerOrderLine.objects.get(pk=line), TechnicalPackage.objects.get(pk=package))
grades = {g.code: g for g in QualityGrade.objects.filter(applies_to='PRODUCT', status='APPROVED')}
with transaction.atomic():
    counts = seed_product_quality(grades, ordered)
assert counts == {'records': 4, 'withdrawn': 1, 'given_back': 1, 'issued': 1}, counts
" >/dev/null 2>"$OUT/app_phase08_product_runtime.err"
); then record "app: PHASE_08 inspection, decision, release, hold, return and reversal as the app role" PASS; else record "app: PHASE_08 product quality rows as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase08_product_runtime.err" | tail -n1 | cut -c1-200)"; fi
echo "== app role: PHASE_09 tables (09.2 part A grants, work-ahead)"
# grants.sql "PHASE_09 / 09.2": no hard delete except the lines of a DRAFT shipment (triggers).
P09_NO_DELETE="fg_location dispatch_sales_document dispatch_sales_document_line dispatch_shipment
  fg_receipt fg_receipt_discrepancy fg_count fg_count_line fg_stock_balance
  dispatch_pick dispatch_delivery_proof dispatch_return"
P09_APPEND_ONLY="fg_stock_ledger dispatch_return_outcome dispatch_serial_closeout"
for t in $P09_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P09_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
expect_denied "app: DISABLE the stock balance guard" "$APP" "ALTER TABLE fg_stock_balance DISABLE TRIGGER USER"
expect_denied "app: drop the proof of the ledger kinds" "$APP" "CREATE OR REPLACE FUNCTION phase09_unproven_ledger_kind_closed() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: TRUNCATE the stock ledger" "$APP" "TRUNCATE fg_stock_ledger CASCADE"
expect_denied "app: DISABLE the shipment guards" "$APP" "ALTER TABLE dispatch_shipment DISABLE TRIGGER USER"
expect_denied "app: drop the proof of the shipment states" "$APP" "CREATE OR REPLACE FUNCTION phase09_unproven_state_closed() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: DROP the drawn quantity limit" "$APP" "ALTER TABLE dispatch_sales_document_line DROP CONSTRAINT ck_dispatch_sales_document_line_drawn_within_qty"
expect_denied "app: DISABLE the return guards" "$APP" "ALTER TABLE dispatch_return DISABLE TRIGGER USER"
expect_denied "app: TRUNCATE returns" "$APP" "TRUNCATE dispatch_return CASCADE"
expect_denied "app: TRUNCATE sales documents" "$APP" "TRUNCATE dispatch_sales_document CASCADE"
gap09="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(dispatch|fg)_' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap09" ]; then record "PHASE_09 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_09 guarded tables: privileges revoked" FAIL "$gap09"; fi
n09="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(dispatch|fg)_' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected09=$(echo $P09_NO_DELETE $P09_APPEND_ONLY | wc -w)
if [ "$n09" = "$expected09" ]; then record "PHASE_09 guarded tables = the probed lists ($n09)" PASS; else record "PHASE_09 guarded tables = the probed lists" FAIL "triggers on $n09, probed $expected09"; fi
# document entered, two shipments matched, one reopened, one cancelled (every trigger under least privilege)
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from platform_core.devtools.phase09_factories import seed_dispatch_core
with transaction.atomic():
    counts = seed_dispatch_core()
assert counts == {'drawn_after_match': 10, 'drawn_after_reopen': 7, 'drawn_after_cancel': 0}, counts
" >/dev/null 2>"$OUT/app_phase09_runtime.err"
); then record "app: PHASE_09 document, two matches, reopen and cancel as the app role" PASS; else record "app: PHASE_09 rows as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase09_runtime.err" | tail -n1 | cut -c1-200)"; fi
# 09.2 parts B1 and B2: the whole path of the store and of the delivery as the app role; the order line and its released
# package are made by the admin first, as for 08.2b
p09_seed() { # function | the counts it returns | tag | label
  local goods
  goods="$(cd "$ROOT/backend" && PGDATABASE="$DB" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -v 0 -c "
from django.db import transaction
from platform_core.devtools.phase08_product_factories import ordered_goods
with transaction.atomic():
    line, package = ordered_goods()
print('GOODS', line.pk, package.pk)
" 2>"$OUT/app_phase09_$3_setup.err" | sed -n 's/^GOODS //p')"
  if (
    cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from platform_core.devtools import phase09_factories
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engineering.models import TechnicalPackage
from platform_core.quality.models import QualityGrade
line, package = '$goods'.split()
ordered = (CustomerOrderLine.objects.get(pk=line), TechnicalPackage.objects.get(pk=package))
grades = {g.code: g for g in QualityGrade.objects.filter(applies_to='PRODUCT', status='APPROVED')}
with transaction.atomic():
    counts = phase09_factories.$1(grades, ordered)
assert counts == $2, counts
" >/dev/null 2>"$OUT/app_phase09_$3_runtime.err"
  ); then record "app: PHASE_09 $4 as the app role" PASS; else record "app: PHASE_09 $4 as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase09_$3_runtime.err" | tail -n1 | cut -c1-200)"; fi
}
p09_seed seed_fg_stock "{'missed': 6, 'a': 9, 'b': 0}" stock "receipt, discrepancy, move, counts and retirement"
p09_seed seed_fg_delivery "{'open_after_three': 7, 'closeouts': ['CLOSE', 'REOPEN', 'CLOSE'], 'ordered': 10, 'in_transit': 3, 'delivered': 7, 'open_returns': 0, 'ever_shipped': True}" delivery "picks, departures, proofs, returns and closeouts"
# 0909: the serial and its order show the delivery, and only as the quantities say (the serial above is CLOSED, its order FULFILLED)
sent09="$(admin -d "$DB" -c "SELECT count(*) FROM identity_serial s JOIN commercial_customer_order_line l ON l.serial_id = s.id JOIN commercial_customer_order o ON o.id = l.order_id WHERE s.status = 'CLOSED' AND o.status = 'FULFILLED'")"
if [ "$sent09" = "1" ]; then record "0909: the delivered serial is CLOSED and its order FULFILLED" PASS; else record "0909: the delivered serial and its order" FAIL "found $sent09"; fi
p09_seed seed_shippable "{'serial': 'IN_PRODUCTION', 'order': 'RELEASED_TO_PLAN'}" shippable "goods that wait"
for to in ALLOCATED IN_PRODUCTION PARTIALLY_DELIVERED DELIVERED; do
  expect_refused "app: serial CLOSED -> $to without goods" "$APP" "UPDATE identity_serial SET status = '$to' WHERE status = 'CLOSED'" ck_identity_serial_
done
for to in PARTIALLY_DELIVERED DELIVERED CLOSED; do
  expect_refused "app: serial IN_PRODUCTION -> $to without goods" "$APP" "UPDATE identity_serial SET status = '$to' WHERE status = 'IN_PRODUCTION'" ck_identity_serial_
done
for to in RELEASED_TO_PLAN PARTIAL_FULFILLED CLOSED; do
  expect_refused "app: order FULFILLED -> $to" "$APP" "UPDATE commercial_customer_order SET status = '$to' WHERE status = 'FULFILLED'" ck_commercial_order_
done
for to in PARTIAL_FULFILLED FULFILLED CLOSED; do
  expect_refused "app: order RELEASED_TO_PLAN -> $to without goods" "$APP" "UPDATE commercial_customer_order SET status = '$to' WHERE status = 'RELEASED_TO_PLAN'" ck_commercial_order_
done
expect_denied "app: DISABLE the serial status proof (0909)" "$APP" "ALTER TABLE identity_serial DISABLE TRIGGER trg_dispatch_serial_status_follows"
expect_denied "app: replace what the quantities say (0909)" "$APP" "CREATE OR REPLACE FUNCTION phase09_delivery_status(p_serial uuid) RETURNS text LANGUAGE sql AS 'SELECT ''CLOSED'''"
expect_ok "ro: SELECT the demand view (0909 calls a function of PHASE_09 in it)" "$RO" "SELECT count(*), sum(quantity) FROM planning_demand_v"
expect_refused "app: write a stock balance directly" "$APP" "UPDATE fg_stock_balance SET on_hand_qty = on_hand_qty + 1, updated_by_id = created_by_id" ck_fg_stock_balance_ledger_only
expect_refused "app: free the picks of goods that left" "$APP" "UPDATE dispatch_pick SET freed_at = now(), updated_by_id = created_by_id" ck_dispatch_pick_freed_by_shipment
# 0054 matrix v6.0 (DEC-094) rows are migration-only: a withheld cell (06.8 matrix v6.2 / 0061 keeps the
# requirement run withheld - its operation is PLANNED; the QA release belongs to the quality manager alone, matrix v8.0; receipt posting is granted
# by 0061, which also adds warehouse.gap.cancel for warehouse_manager only, DEC-098 (a)) or a cross-duty grant needs a new matrix version; the app role can neither grant it nor assign itself
# a seeded role silently
expect_refused "app: grant the withheld v6.0 requirement run to supply_officer (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'supply.requirement.run', 'SCOPE', '' FROM platform_role r WHERE r.code = 'supply_officer'" ck_role_permission_draft_only
expect_refused "app: grant the v6.0 QA release to warehouse_manager (SoD, ACTIVE role)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'qa.material_hold.release', 'SCOPE', '' FROM platform_role r WHERE r.code = 'warehouse_manager'" ck_role_permission_draft_only
expect_refused "app: grant the v6.2 GAP cancel to warehouse_officer (DEC-098 (a): manager only; ACTIVE role)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'warehouse.gap.cancel', 'SCOPE', '' FROM platform_role r WHERE r.code = 'warehouse_officer'" ck_role_permission_draft_only
expect_denied "app: UPDATE v6.0 permission flags (catalogue is migration-only)" "$APP" "UPDATE platform_permission SET mfa_step_up = false WHERE action = 'supply.requisition.approve'"
nv60="$(admin -d "$DB" -c "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-094' AND matrix_version = '6.0'")"
na60="$(admin -d "$DB" -c "SELECT count(*) FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id WHERE r.decision_id = 'DEC-094'")"
if [ "$nv60" = "37" ] && [ "$na60" = "0" ]; then record "0054 matrix v6.0: 37 permissions, no user assigned to a v6.0 role" PASS; else record "0054 matrix v6.0 catalogue" FAIL "permissions $nv60, assignments $na60"; fi
# 0061 matrix v6.2 (DEC-098 (a)): the one new catalogue row, held by warehouse_manager only
nc62="$(admin -d "$DB" -c "SELECT count(*) FROM platform_permission WHERE action = 'warehouse.gap.cancel' AND decision_id = 'DEC-098' AND matrix_version = '6.2'")"
hc62="$(admin -d "$DB" -c "SELECT coalesce(string_agg(r.code, ',' ORDER BY r.code), '') FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id WHERE rp.permission_action = 'warehouse.gap.cancel'")"
if [ "$nc62" = "1" ] && [ "$hc62" = "warehouse_manager" ]; then record "0061 matrix v6.2: warehouse.gap.cancel held by warehouse_manager only" PASS; else record "0061 matrix v6.2 GAP cancel" FAIL "rows $nc62, holders $hc62"; fi
echo "== app role: PHASE_07 tables (07.2 part A grants)"
P07_NO_DELETE="maintenance_instrument maintenance_order maintenance_spare_part_need production_activity
  production_activity_participant production_batch_operation production_batch_transfer production_bundle
  production_downtime production_line_split_request production_offline_conflict production_reason_code
  production_replacement_request production_rework_order production_shift_handover
  production_shift_instance production_shift_presence production_station production_terminal_device
  production_wip_balance production_work_batch production_work_order"
P07_CLOSE_ONCE="production_fg_receipt production_shift_handover_line production_bundle_label"
P07_APPEND_ONLY="maintenance_calibration_record maintenance_calibration_certificate maintenance_posting production_batch_link production_line_split_request_operation
  production_line_split_request_share production_offline_event production_posting production_work_order_separate_pair
  production_qc_disposition_entry production_qc_disposition_reversal production_qc_submission
  production_quantity_ledger production_quantity_ledger_withdrawal
  production_replacement_request_allowance production_replacement_request_scrap
  production_shift_target_revision"
for t in $P07_NO_DELETE $P07_CLOSE_ONCE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P07_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
expect_ok "app: SELECT PHASE_07 tables" "$APP" "SELECT (SELECT count(*) FROM production_quantity_ledger) + (SELECT count(*) FROM production_wip_balance)"
expect_denied "app: TRUNCATE quantity ledger" "$APP" "TRUNCATE production_quantity_ledger"
expect_denied "app: DISABLE balance guard" "$APP" "ALTER TABLE production_wip_balance DISABLE TRIGGER USER"
P07_RE="^production_|$P07_MAINTENANCE"
gap07="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P07_RE' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND c.relname <> ALL (string_to_array('$P07_CLOSE_ONCE', ' ')) AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap07" ]; then record "PHASE_07 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_07 guarded tables: privileges revoked" FAIL "$gap07"; fi
n07="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P07_RE' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected07=$(echo $P07_NO_DELETE $P07_CLOSE_ONCE $P07_APPEND_ONLY | wc -w)
if [ "$n07" = "$expected07" ]; then record "PHASE_07 guarded tables = the probed lists ($n07)" PASS; else record "PHASE_07 guarded tables = the probed lists" FAIL "triggers on $n07, probed $expected07"; fi
expect_refused "app: grant the withheld v7.0 order cancel (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'production.order.cancel', 'SCOPE', '' FROM platform_role r WHERE r.code = 'production_manager'" ck_role_permission_draft_only
nv70="$(admin -d "$DB" -c "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-112' AND matrix_version = '7.0'")"
if [ "$nv70" = "44" ]; then record "matrix v7.0: 44 permissions" PASS; else record "matrix v7.0 catalogue" FAIL "permissions $nv70"; fi
# PHASE_08 quality matrix (N8-1 = DEC-143): the inspector cannot get the decision, the owner no
# quality approval, and the MFA flag stays; no user is assigned by the migration
expect_refused "app: grant the quality decision to qc_inspector (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'quality.ncr.close', 'SCOPE', '' FROM platform_role r WHERE r.code = 'qc_inspector'" ck_role_permission_draft_only
expect_refused "app: grant a quality approval to owner_admin (DEC-003)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'quality.deviation.approve', 'SCOPE', '' FROM platform_role r WHERE r.code = 'owner_admin'" ck_role_permission_draft_only
expect_denied "app: UPDATE quality permission flags (catalogue is migration-only)" "$APP" "UPDATE platform_permission SET mfa_step_up = false WHERE action = 'quality.deviation.approve'"
expect_denied "app: DELETE a quality permission" "$APP" "DELETE FROM platform_permission WHERE action = 'quality.deviation.approve'"
nq80="$(admin -d "$DB" -c "SELECT count(*) || ' ' || count(*) FILTER (WHERE mfa_step_up AND business_approval AND maker_checker) FROM platform_permission WHERE action LIKE 'quality.%' AND matrix_version = '8.0'")"
nb80="$(admin -d "$DB" -c "SELECT count(*) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id JOIN platform_permission p ON p.action = g.permission_action WHERE p.action LIKE 'quality.%' AND p.business_approval AND r.code NOT IN ('quality_manager', 'commercial_manager')")"
na80="$(admin -d "$DB" -c "SELECT count(*) FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id WHERE r.code IN ('qc_inspector', 'quality_manager')")"
if [ "$nq80" = "28 10" ] && [ "$nb80" = "0" ] && [ "$na80" = "0" ]; then record "quality matrix: 28 permissions, 10 approvals only for the quality and commercial managers, no user assigned" PASS; else record "quality matrix catalogue" FAIL "permissions $nq80, other approvers $nb80, assignments $na80"; fi
# matrix 8.1 (0808): the inspector never decides, and only the quality manager does
expect_refused "app: grant the disposition to qa_inspector (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'quality.incoming_inspection.decide', 'SCOPE', '' FROM platform_role r WHERE r.code = 'qa_inspector'" ck_role_permission_draft_only
nq81="$(admin -d "$DB" -c "SELECT count(*) || ' ' || count(*) FILTER (WHERE mfa_step_up AND business_approval AND maker_checker) FROM platform_permission WHERE action LIKE 'quality.%' AND matrix_version = '8.1'")"
nb81="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT r.code, ','), '') FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id JOIN platform_permission p ON p.action = g.permission_action WHERE p.matrix_version = '8.1' AND p.business_approval")"
nr81="$(admin -d "$DB" -c "SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE g.permission_action = 'quality.inspection.record'")"
if [ "$nq81" = "14 6" ] && [ "$nb81" = "quality_manager" ] && [ "$nr81" = "qa_inspector,qc_inspector" ]; then record "quality matrix 8.1: 14 permissions, 6 approvals only for the quality manager, two inspecting roles" PASS; else record "quality matrix 8.1 catalogue" FAIL "permissions $nq81, approvers $nb81, inspectors $nr81"; fi
# DEC-169: own files of quality records, and for these roles no right that changes a document
nu81="$(admin -d "$DB" -c "SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE g.permission_action = 'quality.evidence.upload'")"
nd81="$(admin -d "$DB" -c "SELECT count(*) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE g.permission_action LIKE 'platform.document.%' AND g.permission_action NOT IN ('platform.document.read', 'platform.document.download') AND r.code IN ('qa_inspector', 'qc_inspector', 'quality_manager')")"
if [ "$nu81" = "qa_inspector,qc_inspector,quality_manager" ] && [ "$nd81" = "0" ]; then record "quality files: uploaded by the three quality roles, no document right" PASS; else record "quality files" FAIL "holders $nu81, document rights $nd81"; fi
# matrix 8.2 (0811): names of materials for the three quality roles, instruments for the product inspector, both only to
# read; nothing of the store, of Production or of an order is opened for the product inspector
for cell in material.master.read maintenance.instrument.read; do
  expect_refused "app: take $cell from a quality role (ACTIVE role: new matrix version only)" "$APP" "DELETE FROM platform_role_permission g USING platform_role r WHERE r.id = g.role_id AND r.code = 'qc_inspector' AND g.permission_action = '$cell'" ck_role_permission_draft_only
done
nm82="$(admin -d "$DB" -c "SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE g.permission_action = 'material.master.read' AND r.code IN ('qa_inspector', 'qc_inspector', 'quality_manager')")"
nt82="$(admin -d "$DB" -c "SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE g.permission_action = 'maintenance.instrument.read' AND r.code IN ('qa_inspector', 'qc_inspector', 'quality_manager')")"
nw82="$(admin -d "$DB" -c "SELECT count(*) FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id WHERE (r.code = 'qc_inspector' AND (g.permission_action LIKE 'warehouse.%' OR g.permission_action LIKE 'production.%')) OR (r.code IN ('qa_inspector', 'qc_inspector', 'quality_manager') AND (g.permission_action LIKE 'material.%' OR g.permission_action LIKE 'maintenance.%') AND g.permission_action NOT LIKE '%.read')")"
if [ "$nm82" = "qa_inspector,qc_inspector,quality_manager" ] && [ "$nt82" = "qa_inspector,qc_inspector" ] && [ "$nw82" = "0" ]; then record "quality matrix 8.2: material names and instruments only to read, no right on store or Production for the product inspector" PASS; else record "quality matrix 8.2" FAIL "names $nm82, instruments $nt82, too wide $nw82"; fi
# request of PHASE_06: the lot grade belongs to the quality manager, the hold release still to nobody (DEC-015)
mq80="$(admin -d "$DB" -c "SELECT coalesce(string_agg(g.permission_action || '=' || r.code, ',' ORDER BY g.permission_action), '') FROM (SELECT * FROM platform_role_permission WHERE permission_action IN ('qa.material_grade.set', 'qa.material_hold.release')) g JOIN platform_role r ON r.id = g.role_id")"
if [ "$mq80" = "qa.material_grade.set=quality_manager,qa.material_hold.release=quality_manager" ]; then record "material: lot grade and hold release only by the quality manager" PASS; else record "material grade and hold release" FAIL "$mq80"; fi
echo "== app role: PHASE_05 objects of 0049-0050 and the PHASE_05 runtime (05.7)"
# 0049 matrix v5.0 rows are migration-only; 0050 guard triggers are not removable by the app role
expect_refused "app: grant the v5.0 schedule apply to management_viewer (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'planning.schedule.apply', 'GLOBAL', '' FROM platform_role r WHERE r.code = 'management_viewer'" ck_role_permission_draft_only
expect_denied "app: DISABLE repair-need lifecycle trigger (0050)" "$APP" "ALTER TABLE planning_repair_need DISABLE TRIGGER trg_planning_repair_need_c_lifecycle"
expect_denied "app: DROP input-signal append-only trigger (0050)" "$APP" "DROP TRIGGER trg_planning_input_signal_append_only ON planning_input_signal"
expect_denied "app: TRUNCATE planning input signals (0050)" "$APP" "TRUNCATE planning_input_signal"
# the PHASE_05 runtime under least privilege: roster / calendar / machine, program, scenario + solver run
# (CP-SAT outside a transaction, result in one short transaction), approval, apply (committed schedule),
# planned absence, downtime, input consumer (signals + repair need), all as the app role on the throw-away DB
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from platform_core.devtools.phase05_engine import seed_phase05
counts = seed_phase05(label='roles')
assert counts['schedule_versions'] == 1 and counts['repair_needs'] >= 1 and counts['signals'] >= 1, counts
" >/dev/null 2>"$OUT/app_phase05_runtime.err"
); then record "app: PHASE_05 roster + solver run + approval + apply + absence + downtime + input consumer (05.7) as the app role" PASS; else record "app: PHASE_05 runtime as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase05_runtime.err" | tail -n1 | cut -c1-200)"; fi
for cmd in "run_capacity_solves --status" "run_capacity_solves" "job_status --json"; do
  # shellcheck disable=SC2086
  if (cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py $cmd >/dev/null 2>&1); then
    record "app: manage.py $cmd (05.7)" PASS
  else
    record "app: manage.py $cmd (05.7)" FAIL
  fi
done

echo "== app role: PHASE_06 objects of 0058-0059 and the PHASE_06 runtime (06.7)"
# 0058 / 0059 guard triggers are not removable by the app role
expect_denied "app: DISABLE input-need lifecycle trigger (0058)" "$APP" "ALTER TABLE warehouse_input_need DISABLE TRIGGER trg_warehouse_input_need_c_lifecycle"
expect_denied "app: DROP warehouse input-signal append-only trigger (0058)" "$APP" "DROP TRIGGER trg_warehouse_input_signal_append_only ON warehouse_input_signal"
expect_denied "app: TRUNCATE warehouse input signals (0058)" "$APP" "TRUNCATE warehouse_input_signal"
expect_denied "app: DROP the profile-revision decision-only trigger (0059)" "$APP" "DROP TRIGGER trg_integration_import_profile_revision_d_decision_only ON integration_import_profile_revision"
expect_denied "app: replace the 0059 decision-only function" "$APP" "CREATE OR REPLACE FUNCTION phase06_profile_revision_decision_only() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
# the PHASE_06 runtime under least privilege: item import, import profile + approval, Rahkaran stock import with
# retries (raw cells, staging, STAGED snapshot, conflict item), locations, a move, a QA hold, a blind count
# approved by another person, the warehouse input consumer (outbox drained), all as the app role
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from platform_core.devtools.phase06_engine import seed_phase06
counts = seed_phase06(label='roles')
assert counts['lots'] >= 2 and counts['ledger_entries'] >= 4 and counts['signals'] >= 1, counts
" >/dev/null 2>"$OUT/app_phase06_runtime.err"
); then record "app: PHASE_06 import + profile approval + locations + move + hold + count approval + input consumer (06.7) as the app role" PASS; else record "app: PHASE_06 runtime as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied)' "$OUT/app_phase06_runtime.err" | tail -n1 | cut -c1-200)"; fi
for cmd in "job_status --json" "outbox_status --json"; do
  # shellcheck disable=SC2086
  if (cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py $cmd >/dev/null 2>&1); then
    record "app: manage.py $cmd after the PHASE_06 runtime (06.7)" PASS
  else
    record "app: manage.py $cmd after the PHASE_06 runtime (06.7)" FAIL
  fi
done

echo "== readonly role"
expect_ok "ro: SELECT audit" "$RO" "SELECT count(*) FROM platform_audit_event"
expect_ok "ro: SELECT outbox" "$RO" "SELECT count(*) FROM platform_outbox_event"
expect_denied "ro: INSERT audit" "$RO" "$AUDIT_INSERT"
expect_denied "ro: UPDATE integration source" "$RO" "UPDATE platform_integration_source SET name_fa = name_fa"
expect_denied "ro: DELETE outbox" "$RO" "DELETE FROM platform_outbox_event"
expect_ok "ro: SELECT role grants" "$RO" "SELECT count(*) FROM platform_role_permission"
expect_denied "ro: UPDATE user" "$RO" "UPDATE platform_user SET display_name = display_name"

echo "== audit trigger still enabled and rows intact"
disabled="$(admin -d "$DB" -c "SELECT count(*) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND (c.relname LIKE 'platform\_%' OR c.relname LIKE 'identity\_%' OR c.relname LIKE 'commercial\_%' OR c.relname LIKE 'engineering\_%' OR c.relname LIKE 'toolroom\_%' OR c.relname LIKE 'supply\_%' OR c.relname LIKE 'material\_%') AND g.tgenabled <> 'O'")"
if [ "$disabled" = "0" ]; then record "all platform triggers enabled" PASS; else record "all platform triggers enabled" FAIL "$disabled disabled"; fi
state="$(admin -d "$DB" -c "SELECT string_agg(tgname || '=' || tgenabled::text, ',' ORDER BY tgname) FROM pg_trigger WHERE tgrelid = 'platform_audit_event'::regclass AND NOT tgisinternal")"
if [ "$state" = "trg_audit_event_append_only=O,trg_audit_event_no_truncate=O" ]; then record "audit triggers enabled" PASS "$state"; else record "audit triggers enabled" FAIL "$state"; fi
rows="$(admin -d "$DB" -c "SELECT count(*) FROM platform_audit_event WHERE action = 'platform.ops.roles_check'")"
if [ "$rows" = "2" ]; then record "audit rows written by app are intact (2)" PASS; else record "audit rows written by app are intact (2)" FAIL "found $rows"; fi

{
  printf '{\n  "server_version": "%s",\n  "passed": %d,\n  "failed": %d,\n  "checks": [\n' \
    "$(admin -d postgres -c 'SHOW server_version')" "$PASS" "$FAIL"
  for i in "${!RESULTS[@]}"; do
    sep=","; [ "$i" -eq $((${#RESULTS[@]} - 1)) ] && sep=""
    printf '    %s%s\n' "${RESULTS[$i]}" "$sep"
  done
  printf '  ]\n}\n'
} > "$OUT/roles_check.json"

echo "== roles check: passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
