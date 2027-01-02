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
#      removable, and the PHASE_06 runtime as the app role (seed_phase06, job_status, outbox_status)
#      PHASE_11 (11.2, 11.7, preparatory): no hard delete, append-only trace, and the runtime as the app role:
#      rule / layout publish and rollback, values, a simulation, a question, retention, the runner commands
#   4. as the READONLY role: SELECT works, writes are refused
#   5. always drop the database and the roles (trap)
#
# The connection is the existing admin/test login from the libpq environment (PGHOST/PGPORT/PGUSER/
# PGPASSWORD or ~/.pgpass) - it is not changed and its password is never printed. The checked roles never
# log in: the admin session switches to them with the `role` setting, so no password is generated, stored
# or logged. Privilege checks use the current role exactly as for a login of that role.
#
# Usage: ops/db/roles_check.sh <output-dir>      (writes roles_check.json; human log on stdout)
# Env:   PG_BIN, PYTHON (default: repo .venv python), ROLES_DB (default aleekhan_roles_check)
set -uo pipefail

OUT="${1:?usage: roles_check.sh <output-dir>}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PSQL="${PG_BIN:+$PG_BIN/}psql"
DB="${ROLES_DB:-aleekhan_roles_check}"
case "$DB" in *[!a-z0-9_]*|"") echo "ROLES_DB must match [a-z0-9_]+" >&2; exit 2 ;; esac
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
  [ -z "${AI_KEYS:-}" ] || rm -rf "$AI_KEYS"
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
gap="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(engineering|toolroom|supply)_|^commercial_cliche_artwork' AND c.relname !~ '^supply_(supplier|purchase_requisition|order|order_line|eta_revision|requirement_run|requirement_row)$' AND c.relname !~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet|style_time_group|style_time_group_member)$' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap" ]; then record "PHASE_03 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_03 guarded tables: privileges revoked" FAIL "$gap"; fi
n03="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(engineering|toolroom|supply)_|^commercial_cliche_artwork' AND c.relname !~ '^supply_(supplier|purchase_requisition|order|order_line|eta_revision|requirement_run|requirement_row)$' AND c.relname !~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet|style_time_group|style_time_group_member)$' AND g.tgname ~ '_(no_delete|append_only)\$'")"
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
  engineering_time_standard engineering_production_sheet engineering_bom_import_column_map
  engineering_style_time_group"
P04_APPEND_ONLY="engineering_time_observation_correction engineering_style_time_group_member"
P04_CHILDREN="engineering_bom_node engineering_bom_line engineering_opc_operation engineering_opc_dependency
  engineering_opc_resource_requirement"
# 0064: the style time group members are draft-only on INSERT AND append-only (no app DELETE), so they are counted
# with the draft-only children but probed in P04_APPEND_ONLY, not by the DELETE probe below
P04_DRAFT_ONLY_APPEND="engineering_style_time_group_member"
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
gap04="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND (c.relname ~ '^material_' OR c.relname ~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet|style_time_group|style_time_group_member)$') AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap04" ]; then record "PHASE_04 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_04 guarded tables: privileges revoked" FAIL "$gap04"; fi
n04="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND (c.relname ~ '^material_' OR c.relname ~ '^engineering_(material_role|colour|finish|print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|time_[a-z_]+|production_sheet|style_time_group|style_time_group_member)$') AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected04=$(( $(echo $P04_NO_DELETE | wc -w) + $(echo $P04_APPEND_ONLY | wc -w) ))
if [ "$n04" = "$expected04" ]; then record "PHASE_04 guarded tables = the probed lists ($n04)" PASS; else record "PHASE_04 guarded tables = the probed lists" FAIL "triggers on $n04, probed $expected04"; fi
nd04="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND g.tgname ~ '_e_draft_only\$' AND c.relname ~ '^engineering_'")"
if [ "$nd04" = "$(( $(echo $P04_CHILDREN | wc -w) + $(echo $P04_DRAFT_ONLY_APPEND | wc -w) ))" ]; then record "PHASE_04 draft-only children = the probed list ($nd04)" PASS; else record "PHASE_04 draft-only children" FAIL "found $nd04"; fi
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
# 0064 matrix v6.4 (DEC-011 item 6): style time groups - the approval is held by engineering_approver only and the app
# role cannot give it to the maker role (ACTIVE role: new matrix version only); the group guards are not removable
expect_refused "app: grant the v6.4 group approval to engineering_officer (ACTIVE role: new matrix version only)" "$APP" "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) SELECT r.id, 'engineering.style_time_group.approve', 'SCOPE', '' FROM platform_role r WHERE r.code = 'engineering_officer'" ck_role_permission_draft_only
hp64="$(admin -d "$DB" -c "SELECT coalesce(string_agg(r.code || ':' || rp.permission_action, ',' ORDER BY rp.permission_action, r.code), '') FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id WHERE rp.permission_action LIKE 'engineering.style_time_group.%'")"
if [ "$hp64" = "engineering_approver:engineering.style_time_group.approve,engineering_officer:engineering.style_time_group.manage,engineering_approver:engineering.style_time_group.read,engineering_officer:engineering.style_time_group.read,planning_manager:engineering.style_time_group.read,production_manager:engineering.style_time_group.read" ]; then record "0064 matrix v6.4: style time group grants (officer makes, approver approves, planning / production managers read)" PASS; else record "0064 matrix v6.4 style time group grants" FAIL "grants $hp64"; fi
expect_denied "app: UPDATE permission MFA flag (v6.4 group approval)" "$APP" "UPDATE platform_permission SET mfa_step_up = false WHERE action = 'engineering.style_time_group.approve'"
expect_denied "app: DISABLE the 0064 group lifecycle guard" "$APP" "ALTER TABLE engineering_style_time_group DISABLE TRIGGER trg_engineering_style_time_group_c_lifecycle"
expect_denied "app: DROP the 0064 member draft-only trigger" "$APP" "DROP TRIGGER trg_engineering_style_time_group_member_e_draft_only ON engineering_style_time_group_member"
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
gap05="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(planning|resource|workforce|maintenance)_' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap05" ]; then record "PHASE_05 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_05 guarded tables: privileges revoked" FAIL "$gap05"; fi
n05="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(planning|resource|workforce|maintenance)_' AND g.tgname ~ '_(no_delete|append_only)\$'")"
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
# 0054 matrix v6.0 (DEC-094) rows are migration-only: a withheld cell (06.8 matrix v6.2 / 0061 keeps the
# requirement run withheld - its operation is PLANNED - and QA release for DEC-143; receipt posting is granted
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
echo "== app role: PHASE_11 tables (11.2 grants, preparatory)"
# grants.sql "PHASE_11 / 11.2": probed lists = the tables with a no-delete / append-only trigger of 1102 and 1104
P11_NO_DELETE="platform_rule_definition platform_rule_revision platform_rule_golden_case platform_rule_simulation
  platform_form_layout platform_form_layout_revision platform_dynamic_field_value_set platform_dynamic_field_value
  platform_ai_gateway platform_ai_conversation platform_ai_request platform_ai_tool_permission
  platform_ai_action_proposal platform_ai_usage platform_dynamic_field_retirement"
P11_APPEND_ONLY="platform_health_sample platform_ai_budget platform_ai_tool_call platform_ai_source_reference"
for t in $P11_NO_DELETE; do
  expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"
done
for t in $P11_APPEND_ONLY; do
  expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"
  expect_denied "app: DELETE $t (append-only)" "$APP" "DELETE FROM $t"
done
P11_RE="^platform_(rule_|form_layout|dynamic_field_(value|retirement)|health_sample|ai_)"
gap11="$(admin -d "$DB" -c "SELECT coalesce(string_agg(DISTINCT c.relname, ','), '') FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P11_RE' AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_table_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap11" ]; then record "PHASE_11 guarded tables: privileges revoked from the app role" PASS; else record "PHASE_11 guarded tables: privileges revoked" FAIL "$gap11"; fi
n11="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '$P11_RE' AND g.tgname ~ '_(no_delete|append_only)\$'")"
expected11=$(( $(echo $P11_NO_DELETE | wc -w) + $(echo $P11_APPEND_ONLY | wc -w) ))
if [ "$n11" = "$expected11" ]; then record "PHASE_11 guarded tables = the probed lists ($n11)" PASS; else record "PHASE_11 guarded tables = the probed lists" FAIL "triggers on $n11, probed $expected11"; fi
expect_denied "app: UPDATE AI placeholder" "$APP" "UPDATE platform_ai_pseudonym SET id = id"
expect_denied "app: INSERT a second AI gateway" "$APP" "INSERT INTO platform_ai_gateway (id, state) VALUES (2, 'OFF')"
expect_denied "app: DISABLE AI gateway guard" "$APP" "ALTER TABLE platform_ai_gateway DISABLE TRIGGER USER"
expect_denied "app: replace the 1102 gateway guard" "$APP" "CREATE OR REPLACE FUNCTION phase11_ai_gateway_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_refused "app: switch the AI gateway ON without provider, decisions and budget" "$APP" "UPDATE platform_ai_gateway SET state = 'ON' WHERE id = 1" ck_ai_gateway_on
# the synthetic builders of the 11.2 tests as the app role (helper functions, purge of placeholders); rolled back
if (
  cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py shell -c "
from django.db import transaction
from django.db.models.functions import Now
from platform_core.ai.models import AiGateway, AiPseudonym, AiRequest
from platform_core.devtools import phase02_factories as f2, phase11_factories as f
from platform_core.params.layout_models import DynamicFieldValue, DynamicFieldValueSet
assert AiGateway.objects.get().state == 'OFF'
with transaction.atomic():
    f.published_rule(); fld = f.dynamic_field(); f.published_layout(fields=[f.entry(fld.field_key)])
    c = f2.customer(); vs = DynamicFieldValueSet.objects.create(entity_scope='customer', entity_id=c.pk)
    DynamicFieldValue.objects.create(value_set=vs, field=fld, value='syn')
    f.retire(f.dynamic_field())
    req = f.running_request(); f.pseudonym(req, customer=c); f.source(req, f.tool_call(req))
    AiRequest.objects.filter(pk=req.pk).update(state='ANSWERED', answer_ciphertext=b'x', finished_at=Now())
    AiRequest.objects.filter(pk=req.pk).update(text_deleted_at=Now(), question_ciphertext=None, outbound_question_ciphertext=None, answer_ciphertext=None)
    assert not AiPseudonym.objects.exists()
    transaction.set_rollback(True)
assert AiGateway.objects.get().state == 'OFF'
" >/dev/null 2>"$OUT/app_phase11_rows.err"
); then record "app: PHASE_11 rule, field, layout, value and AI trace rows under least privilege (rolled back)" PASS; else record "app: PHASE_11 rows as the app role" FAIL "$(grep -E '^[A-Za-z_.]+(Error|Exception|Denied|Violation|Privilege)' "$OUT/app_phase11_rows.err" | tail -n1 | cut -c1-200)"; fi
echo "== app role: the PHASE_11 runtime (11.7, preparatory)"
# The proposed permissions and two synthetic roles are written by the administrator (DEC-134 is OPEN, no migration
# creates them; the app role is refused, see the checks of the catalogue above). Everything after that runs as the
# app role: rule and layout published and put back by a second person, values, a simulation and a question of the
# assistant run by their commands (scripted provider, nothing is sent), a note, the retention, the health commands.
export ALEEKHAN_DATA_KEYS="roles-1:$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n')"
export ALEEKHAN_DATA_KEY_CURRENT="roles-1"  # random, only in the environment of this run
# the keys of a month (11.7) in a directory of this run, deleted at the end
AI_KEYS="$(mktemp -d)" || exit 1  # mode 0700
export ALEEKHAN_AI_KEY_DIR="$AI_KEYS"
unset ALEEKHAN_DOCUMENT_STORAGE_ROOT || true
p11() {  # role action...
  local role="$1"; shift
  (cd "$ROOT" && PGDATABASE="$DB" PGOPTIONS="${role:+-c role=$role}" ALEEKHAN_ENV=test "$PYTHON" ops/backup/drill_phase11.py "$@" 2>"$OUT/app_phase11_runtime.err")
}
p11_reason() { grep -E '(Error|Exception|Denied|Violation|Privilege|unexpected)' "$OUT/app_phase11_runtime.err" | tail -n1 | cut -c1-200; }
if p11 "$APP" prepare; then record "app: write the permission catalogue of PHASE_11" FAIL "it was ALLOWED"; else record "app: cannot write the permission catalogue of PHASE_11" PASS "$(p11_reason)"; fi
p11 "" prepare || record "administrator: synthetic permission rows" FAIL "$(p11_reason)"
if p11 "$APP" seed; then record "app: rule publish + rollback, layout, values, a simulation and a question run by their commands (11.7) as the app role" PASS; else record "app: PHASE_11 runtime as the app role" FAIL "$(p11_reason)"; fi
if p11 "$APP" read; then record "app: the texts open for the program" PASS; else record "app: the texts open for the program" FAIL "$(p11_reason)"; fi
if p11 "$APP" purge; then record "app: run_ai_retention deletes the texts (clock 91 days ahead) as the app role" PASS; else record "app: run_ai_retention as the app role" FAIL "$(p11_reason)"; fi
if p11 "$APP" destroy; then record "app: run_ai_retention destroys the key of the month and records it (clock after its 90 days)" PASS; else record "app: the key of the month" FAIL "$(p11_reason)"; fi
if p11 "$RO" purge; then record "ro: run_ai_retention" FAIL "it was ALLOWED"; else record "ro: cannot run the retention" PASS "$(p11_reason)"; fi
for cmd in "run_ai_requests" "run_rule_simulations" "run_ai_retention" "run_housekeeping --queued" "job_status --json" "outbox_status --json"; do
  # shellcheck disable=SC2086
  if (cd "$ROOT/backend" && PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test "$PYTHON" manage.py $cmd >/dev/null 2>"$OUT/app_phase11_runtime.err"); then
    record "app: manage.py $cmd (11.7)" PASS
  else
    record "app: manage.py $cmd (11.7)" FAIL "$(p11_reason)"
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
