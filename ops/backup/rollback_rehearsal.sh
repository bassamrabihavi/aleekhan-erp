#!/usr/bin/env bash
# Rollback rehearsal (PHASE_01 / 01.7): migrate throw-away databases WITH synthetic data down to the PHASE_01
# DB baseline (platform_core 0010 = 01.2 schema + seed) and forward again. See docs/ops/ROLLBACK.md section 4.
#
# Reference schemas: fresh `migrate platform_core 0010`, fresh `0011`, fresh head.
#
# Scenario A - data, no housekeeping job runs yet (ops/backup/drill_seed.py with DRILL_SKIP_JOB_RUNS=1):
#   migrate platform_core 0010 must succeed; schema == fresh 0010; business rows kept; DISCARDED events back to
#   DEAD_LETTER (0018 reverse); owner_admin back to matrix 1.0; then forward to head: migrate --check clean,
#   schema == fresh head, owner grants restored, the application reads the DB.
# Scenario B - data AND housekeeping job runs (the normal state of a running system):
#   the reverse of 0011 refuses BY DESIGN (PROTECT FK: job runs reference the housekeeping job types; audit
#   integrity runs are append-only evidence) - the rollback stops at 0011 with a clear error, the DB is left
#   at a consistent migration state (schema == fresh 0011) and forward to head works again.
# PHASE_02 / 02.7 - rollback from head (0028) through 0027 to the PHASE_01 baseline 0018 and forward again:
# Scenario C - PHASE_01 data, PHASE_02 schema and seed but no PHASE_02 business rows (DRILL_SKIP_PHASE02=1):
#   migrate platform_core 0018 must succeed; schema == fresh 0018; PHASE_01 rows kept; no identity_* /
#   commercial_* table or PHASE_02 function left; forward to head: migrate --check clean, schema == fresh head.
# Scenario D - PHASE_02 data (orders, serials, snapshots, versions, numbers, Planning import, failed apply):
#   the reverse of 0022 refuses BY DESIGN (PROTECT: the PHASE_02 roles are assigned - rolling back a used
#   matrix needs a compensation plan, docs/ops/ROLLBACK.md); 0023-0028 are reversed first and the DB stops at
#   a consistent state (0022 applied); rows kept; forward to head is clean and ops/backup/drill_verify_phase02.py
#   passes (gapless serials, versions, snapshots, number counters re-positioned by 0025, import batches).
# Scenarios A and B seed without PHASE_02 rows (DRILL_SKIP_PHASE02=1): they rehearse the PHASE_01 path.
# PHASE_03 / 03.7 - rollback of the PHASE_03 integration migrations with PHASE_03 data (scenarios A-D seed no
# PHASE_03 rows, DRILL_SKIP_PHASE03=1):
# Scenario E - PHASE_03 data incl. a FAILED DXF run re-queued as attempt 2 (DEC-073 (a)): the reverse of 0038 is
#   refused BY DESIGN (the old three-column input key would be violated - a used retry history needs a
#   compensation plan, never a silent delete; REV-0362); the DB stays at head (schema == fresh head), rows kept,
#   forward clean and ops/backup/drill_verify_phase03.py passes.
# Scenario F - PHASE_03 data without a re-queue (DRILL_SKIP_PHASE03_RETRY=1): rollback to 0036 reverses 0038
#   (attempt columns gone, rows kept) and stops BY DESIGN at 0037 (the executed DXF runs reference their
#   ``dxf_extraction`` job runs: FK refuses the 0037 job-type unseed); schema == fresh 0037; forward to head is
#   clean and the PHASE_03 invariants pass (every run attempt 1 again).
# PHASE_04 / 04.7 - rollback of the PHASE_04 migrations 0039-0045 with PHASE_04 data written through the engine
# (scenarios A-F seed no PHASE_04 rows, DRILL_SKIP_PHASE04=1):
# Scenario G - PHASE_04 data incl. a PROPOSED legacy BOM column map (an engineering decision pending): rollback
#   to 0038 is refused BY DESIGN at the first step - the 0045 reverse refuses (PHASE04_ROLLBACK_REFUSED) while a
#   column map exists; the DB stays at head (schema == fresh head), rows kept, forward clean and
#   ops/backup/drill_verify_phase04.py passes.
# Scenario H - PHASE_04 data without a column map and without a holder of a matrix v4.0 role
#   (DRILL_SKIP_PHASE04_MAP=1, DRILL_SKIP_PHASE04_V40_ROLES=1): rollback to 0041 reverses 0045 (sources disabled,
#   rows kept) and 0044 (release pin columns), then stops BY DESIGN at 0043: the BOM / OPC / study numbers
#   already drawn from the 0043 counter kinds violate the restored kind CHECK (a used numbering needs a
#   compensation plan, never a silent delete; below it 0041 would refuse too while PHASE_04 rows exist);
#   schema == fresh 0043; forward to head is clean (sources enabled again) and the PHASE_04 invariants pass.
# PHASE_05 / 05.7 - rollback of the PHASE_05 migrations 0046-0050 with PHASE_05 data written through the engine
# (scenarios A-H seed no PHASE_05 rows, DRILL_SKIP_PHASE05=1):
# Scenario I - PHASE_05 data incl. planning input signals and an OPEN repair need (05.6 consumer): rollback to
#   0045 is refused BY DESIGN at the first step - the 0050 reverse refuses (PHASE05_INTEGRATION_ROLLBACK_REFUSED)
#   while a signal / need exists; the DB stays at head (schema == fresh head), rows kept, forward clean and
#   ops/backup/drill_verify_phase05.py passes.
# Scenario J - PHASE_05 data without signals and without a holder of a role created by matrix v5.0
#   (DRILL_SKIP_PHASE05_SIGNALS=1, DRILL_SKIP_PHASE05_V50_ROLES=1; the run approved by owner_admin): rollback to
#   0045 reverses 0050 (empty integration tables dropped) and 0049 (matrix v5.0 rows removed, re-used roles back
#   to their previous version), then stops BY DESIGN at 0048 (PHASE05_ROLLBACK_REFUSED: PHASE_05 rows and
#   capacity_solve job runs exist - a used planning history needs a compensation plan, never a silent delete);
#   schema == fresh 0048; forward to head is clean (matrix v5.0 again) and the PHASE_05 invariants pass.
# PHASE_06 / 06.7 - rollback of the PHASE_06 migrations 0051-0059. Scenarios A-J seed no PHASE_06 rows
# (DRILL_SKIP_PHASE06=1) and drain the outbox of their PHASE_05 seed WITHOUT the 06.6 warehouse consumer
# (DRILL_WAREHOUSE_CONSUMER=0: a system on which PHASE_06 never ran - otherwise the 0058 reverse refuses first);
# since head moved past 0050, scenario I now stops at 0050 and compares with a fresh 0050 reference.
# Scenario K - PHASE_06 data written through the engine incl. warehouse input signals (06.6 consumer): rollback
#   to 0050 reverses 0059 (trigger only) and is refused BY DESIGN at 0058 (PHASE06_INTEGRATION_ROLLBACK_REFUSED)
#   while a signal / need exists; schema == fresh 0058, rows kept, forward clean and
#   ops/backup/drill_verify_phase06.py passes.
# Scenario L - PHASE_06 rows written by the synthetic builders only, no signals and no holder of a matrix v6.0
#   role (DRILL_SKIP_PHASE06_SIGNALS=1, DRILL_SKIP_PHASE06_V60_ROLES=1): rollback to 0050 reverses 0059-0054
#   (empty integration tables, matrix v6.0 rows removed, re-used roles back to their previous version) and stops
#   BY DESIGN at 0053 (PHASE06_ROLLBACK_REFUSED: PHASE_06 rows exist - a used warehouse history needs a
#   compensation plan, never a silent delete); schema == fresh 0053; forward to head is clean (matrix v6.0
#   again) and the stock invariants of drill_verify_phase06.py pass (VERIFY_SCOPE=stock).
# PHASE_09 / 09.7 - rollback of the PHASE_09 migrations 0900-0911. Scenarios A-L seed no PHASE_09 rows
# (DRILL_SKIP_PHASE09=1), so they pass through 0911-0900 on their way down.
# Scenario M - all PHASE_09 rows, with serials and orders in a delivery state: rollback to 0809 is refused BY
#   DESIGN after 0911 and 0910, which hold nothing here (PHASE09_ROLLBACK_REFUSED of 0909); the DB stays at 0909, rows
#   kept, forward clean (schema == fresh head) and ops/backup/drill_verify_phase09.py passes.
# Scenario N - documents and stock, but nothing picked and nothing gone (DRILL_SKIP_PHASE09_DELIVERY=1): rollback
#   to 0809 reverses 0911-0906 and stops BY DESIGN at 0905 (PHASE09_ROLLBACK_REFUSED: receipts and ledger entries
#   exist); schema == fresh 0905; forward to head is clean and the stock invariants pass (VERIFY_SCOPE=stock).
#
# Database names must start with test_ (throw-away only; the seed additionally refuses anything that is not
# test_aleekhan_drill_*). Connection: libpq env; the password is never printed. All databases are dropped at
# the end (trap); the report is written to <output-dir>/rehearsal_report.json.
#
# Usage: ops/backup/rollback_rehearsal.sh <output-dir>
# Env:   PG_BIN, PYTHON (default repo .venv python), REHEARSAL_PREFIX (default test_aleekhan_drill_rb),
#        REHEARSAL_ROWS (default 50), ALEEKHAN_MACHINE (label in the report)
set -uo pipefail

OUT="${1:?usage: rollback_rehearsal.sh <output-dir>}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PSQL="${PG_BIN:+$PG_BIN/}psql"
PG_DUMP="${PG_BIN:+$PG_BIN/}pg_dump"
PREFIX="${REHEARSAL_PREFIX:-test_aleekhan_drill_rb}"
ROWS="${REHEARSAL_ROWS:-50}"
T10="0010_seed_phase01_catalogue"
T11="0011_phase01_engine"
T18="0018_outbox_discard_and_orphan_job"
T22="0022_dec057_matrix_v20"
T36="0036_dec062_engineering_read_rights"
T37="0037_phase03_integration"
T38="0038_dec073_dxf_run_retry"
T41="0041_phase04_seed_catalogue"
T43="0043_phase04_engine_guards"
T45="0045_phase04_integration"
T48="0048_phase05_seed_catalogue"
T50="0050_phase05_integration"
T53="0053_phase06_rollback_guard"
T58="0058_phase06_integration"
T809="0809_phase08_count_raises_released_lot"
T905="0905_phase09_fg_stock_rollback_guard"
case "$PREFIX" in test_aleekhan_drill*) ;; *) echo "REHEARSAL_PREFIX must start with test_aleekhan_drill" >&2; exit 2 ;; esac
case "$PREFIX$ROWS" in *[!a-z0-9_]*) echo "REHEARSAL_PREFIX/REHEARSAL_ROWS: [a-z0-9_] only" >&2; exit 2 ;; esac
DBS=("${PREFIX}_ref10" "${PREFIX}_ref11" "${PREFIX}_ref18" "${PREFIX}_ref22" "${PREFIX}_ref37" "${PREFIX}_ref43"
     "${PREFIX}_head" "${PREFIX}_a" "${PREFIX}_b" "${PREFIX}_c" "${PREFIX}_d" "${PREFIX}_e" "${PREFIX}_f" "${PREFIX}_g"
     "${PREFIX}_h" "${PREFIX}_ref45" "${PREFIX}_ref48" "${PREFIX}_i" "${PREFIX}_j" "${PREFIX}_ref50"
     "${PREFIX}_ref53" "${PREFIX}_ref58" "${PREFIX}_k" "${PREFIX}_l"
     "${PREFIX}_ref0905" "${PREFIX}_m" "${PREFIX}_n")
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/Scripts/python.exe" ]; then PYTHON="$ROOT/.venv/Scripts/python.exe"; else PYTHON="$ROOT/.venv/bin/python"; fi
fi
for v in PGHOST PGPORT PGUSER; do
  if [ -z "${!v:-}" ]; then echo "missing libpq env $v (load the test DB env first)" >&2; exit 2; fi
done
export ALEEKHAN_ENV=test
unset DATABASE_URL || true

STATUS="FAIL"
CHECKS=()
FAILS=0
admin() { "$PSQL" -X -v ON_ERROR_STOP=1 -qAt "$@" | tr -d '\015'; }
check() {
  [ "$2" = PASS ] || FAILS=$((FAILS + 1))
  printf '%-4s %s%s\n' "$2" "$1" "${3:+  ($3)}"
  CHECKS+=("{\"check\": \"$1\", \"result\": \"$2\"}")
}
cleanup() {
  echo "== cleanup: drop ${DBS[*]}"
  for d in "${DBS[@]}"; do
    admin -d postgres -c "DROP DATABASE IF EXISTS $d WITH (FORCE)" >/dev/null 2>&1 || echo "WARN: drop $d failed" >&2
  done
}
trap cleanup EXIT
manage() { (cd "$ROOT/backend" && PGDATABASE="$1" "$PYTHON" manage.py "${@:2}"); }
dump_schema() {  # db file ; drop pg_dump's random \restrict token so dumps compare
  "$PG_DUMP" --schema-only --no-owner --no-privileges -d "$1" | grep -v -E '^\\(un)?restrict ' > "$2"
}
fresh() {
  admin -d postgres -c "DROP DATABASE IF EXISTS $1 WITH (FORCE)" >/dev/null 2>&1
  admin -d postgres -c "CREATE DATABASE $1 ENCODING 'UTF8' TEMPLATE template0" >/dev/null
}
counts() {
  admin -d "$1" -c "SELECT 'users=' || (SELECT count(*) FROM platform_user) || ' units=' || (SELECT count(*) FROM platform_org_unit) || ' tasks=' || (SELECT count(*) FROM platform_work_task) || ' approvals=' || (SELECT count(*) FROM platform_approval_request) || ' revisions=' || (SELECT count(*) FROM platform_document_revision) || ' audit=' || (SELECT count(*) FROM platform_audit_event) || ' outbox=' || (SELECT count(*) FROM platform_outbox_event)"
}
owner_state() {
  admin -d "$1" -c "SELECT matrix_version || '/' || (SELECT count(*) FROM platform_role_permission rp WHERE rp.role_id = r.id) FROM platform_role r WHERE code = 'owner_admin'"
}
seed() {  # db skip_job_runs(0|1) [skip_phase02(0|1), default 1 = the PHASE_01 scenarios A/B]
          #    [skip_phase03(0|1), default 1 = scenarios A-D] [skip_phase03_retry(0|1), default 0]
          #    [skip_phase04(0|1), default 1 = scenarios A-F] [skip_phase04_map(0|1), default 0]
          #    [skip_phase04_v40_roles(0|1), default 0] [skip_phase05(0|1), default 1 = scenarios A-H]
          #    [skip_phase05_signals(0|1), default 0] [skip_phase05_v50_roles(0|1), default 0]
          #    [skip_phase06(0|1), default 1 = scenarios A-J] [skip_phase06_signals(0|1), default 0]
          #    [skip_phase06_v60_roles(0|1), default 0] [skip_phase09(0|1), default 1 = scenarios A-L]
          #    [skip_phase09_delivery(0|1), default 0]
  local wh_consumer=1
  [ "${12:-1}" = "1" ] && wh_consumer=0  # 06.7: no PHASE_06 rows -> the 06.6 warehouse consumer never ran
  manage "$1" migrate --noinput >/dev/null || return 1
  (cd "$ROOT" && PGDATABASE="$1" DRILL_SKIP_JOB_RUNS="$2" DRILL_SKIP_PHASE02="${3:-1}" \
    DRILL_SKIP_PHASE03="${4:-1}" DRILL_SKIP_PHASE03_RETRY="${5:-0}" DRILL_SKIP_PHASE04="${6:-1}" \
    DRILL_SKIP_PHASE04_MAP="${7:-0}" DRILL_SKIP_PHASE04_V40_ROLES="${8:-0}" DRILL_SKIP_PHASE05="${9:-1}" \
    DRILL_SKIP_PHASE05_SIGNALS="${10:-0}" DRILL_SKIP_PHASE05_V50_ROLES="${11:-0}" \
    DRILL_SKIP_PHASE06="${12:-1}" DRILL_SKIP_PHASE06_SIGNALS="${13:-0}" DRILL_SKIP_PHASE06_V60_ROLES="${14:-0}" \
    DRILL_SKIP_PHASE09="${15:-1}" DRILL_SKIP_PHASE09_DELIVERY="${16:-0}" \
    DRILL_WAREHOUSE_CONSUMER="$wh_consumer" "$PYTHON" ops/backup/drill_seed.py "$ROWS")
}
counts09() {  # documents and stock: the tables that exist at 0905
  admin -d "$1" -c "SELECT 'locations=' || (SELECT count(*) FROM fg_location) || ' documents=' || (SELECT count(*) FROM dispatch_sales_document) || ' shipments=' || (SELECT count(*) FROM dispatch_shipment) || ' receipts=' || (SELECT count(*) FROM fg_receipt) || ' discrepancies=' || (SELECT count(*) FROM fg_receipt_discrepancy) || ' ledger=' || (SELECT count(*) FROM fg_stock_ledger) || ' balances=' || (SELECT count(*) FROM fg_stock_balance) || ' counts=' || (SELECT count(*) FROM fg_count) || ' releases=' || (SELECT count(*) FROM quality_release_record) || ' audit=' || (SELECT count(*) FROM platform_audit_event)"
}
counts09m() {  # + the delivery tables (present only while 0906 is applied)
  admin -d "$1" -c "SELECT 'picks=' || (SELECT count(*) FROM dispatch_pick) || ' proofs=' || (SELECT count(*) FROM dispatch_delivery_proof) || ' returns=' || (SELECT count(*) FROM dispatch_return) || ' closing_rows=' || (SELECT count(*) FROM dispatch_serial_closeout)"
}
counts05() {
  admin -d "$1" -c "SELECT 'lines=' || (SELECT count(*) FROM resource_line) || ' calendar_revisions=' || (SELECT count(*) FROM resource_calendar_revision) || ' members=' || (SELECT count(*) FROM workforce_member) || ' absences=' || (SELECT count(*) FROM workforce_planned_absence) || ' machines=' || (SELECT count(*) FROM maintenance_machine) || ' downtimes=' || (SELECT count(*) FROM maintenance_downtime) || ' programs=' || (SELECT count(*) FROM planning_program) || ' runs=' || (SELECT count(*) FROM planning_scenario_run) || ' run_allocations=' || (SELECT count(*) FROM planning_resource_allocation) || ' versions=' || (SELECT count(*) FROM planning_schedule_version) || ' committed_allocations=' || (SELECT count(*) FROM planning_committed_allocation) || ' commitments=' || (SELECT count(*) FROM planning_commitment) || ' job_runs=' || (SELECT count(*) FROM platform_job_run WHERE job_type = 'capacity_solve') || ' audit=' || (SELECT count(*) FROM platform_audit_event)"
}
counts06() {
  admin -d "$1" -c "SELECT 'locations=' || (SELECT count(*) FROM warehouse_location) || ' lots=' || (SELECT count(*) FROM warehouse_material_lot) || ' balances=' || (SELECT count(*) FROM warehouse_lot_balance) || ' ledger=' || (SELECT count(*) FROM warehouse_stock_ledger) || ' holds=' || (SELECT count(*) FROM warehouse_quality_hold) || ' counts=' || (SELECT count(*) FROM warehouse_cycle_count) || ' profiles=' || (SELECT count(*) FROM integration_import_profile) || ' cells=' || (SELECT count(*) FROM integration_source_cell) || ' snapshots=' || (SELECT count(*) FROM warehouse_source_snapshot) || ' audit=' || (SELECT count(*) FROM platform_audit_event)"
}
counts06k() {  # + the 0058 tables (present only while 0058 is applied)
  admin -d "$1" -c "SELECT 'signals=' || (SELECT count(*) FROM warehouse_input_signal) || ' needs=' || (SELECT count(*) FROM warehouse_input_need)"
}
counts05i() {  # + the 0050 tables (present only while 0050 is applied)
  admin -d "$1" -c "SELECT 'signals=' || (SELECT count(*) FROM planning_input_signal) || ' needs=' || (SELECT count(*) FROM planning_repair_need)"
}
counts04() {
  admin -d "$1" -c "SELECT 'items=' || (SELECT count(*) FROM material_item) || ' uoms=' || (SELECT count(*) FROM material_uom) || ' boms=' || (SELECT count(*) FROM engineering_bom_revision) || ' bom_lines=' || (SELECT count(*) FROM engineering_bom_line) || ' opc=' || (SELECT count(*) FROM engineering_opc_revision) || ' deps=' || (SELECT count(*) FROM engineering_opc_dependency) || ' studies=' || (SELECT count(*) FROM engineering_time_study) || ' observations=' || (SELECT count(*) FROM engineering_time_observation) || ' corrections=' || (SELECT count(*) FROM engineering_time_observation_correction) || ' bom_imports=' || (SELECT count(*) FROM engineering_bom_import) || ' batches=' || (SELECT count(*) FROM platform_import_batch) || ' audit=' || (SELECT count(*) FROM platform_audit_event)"
}
counts03() {
  admin -d "$1" -c "SELECT 'artifacts=' || (SELECT count(*) FROM engineering_dxf_artifact) || ' runs=' || (SELECT count(*) FROM engineering_dxf_extraction_run) || ' candidates=' || (SELECT count(*) FROM engineering_die_candidate) || ' tracker_entries=' || (SELECT count(*) FROM engineering_die_tracker_entry) || ' die_codes=' || (SELECT count(*) FROM engineering_die_code) || ' rules=' || (SELECT count(*) FROM engineering_die_code_rule_revision) || ' cliches=' || (SELECT count(*) FROM engineering_cliche) || ' conflicts=' || (SELECT count(*) FROM engineering_cliche_conflict) || ' job_runs=' || (SELECT count(*) FROM platform_job_run) || ' batches=' || (SELECT count(*) FROM platform_import_batch)"
}
counts02() {
  admin -d "$1" -c "SELECT 'customers=' || (SELECT count(*) FROM identity_customer) || ' orders=' || (SELECT count(*) FROM commercial_customer_order) || ' lines=' || (SELECT count(*) FROM commercial_customer_order_line) || ' serials=' || (SELECT count(*) FROM identity_serial) || ' snapshots=' || (SELECT count(*) FROM identity_serial_snapshot) || ' versions=' || (SELECT count(*) FROM commercial_customer_order_version) || ' codes=' || (SELECT count(*) FROM identity_product_code) || ' batches=' || (SELECT count(*) FROM platform_import_batch) || ' conflicts=' || (SELECT count(*) FROM platform_conflict_item) || ' serial_next=' || (SELECT string_agg(next_value::text, ',') FROM identity_serial_counter)"
}
forward_checks() {  # db label
  if manage "$1" migrate --noinput > "$OUT/forward_$2.log" 2>&1 && manage "$1" migrate --check --noinput >/dev/null 2>&1; then
    check "$2: migrate forward to head again, migrate --check clean" PASS
  else
    check "$2: migrate forward to head again, migrate --check clean" FAIL "see forward_$2.log"
  fi
  dump_schema "$1" "$OUT/schema_head_$2.sql"
  if diff -u "$OUT/schema_head_fresh.sql" "$OUT/schema_head_$2.sql" > "$OUT/schema_diff_head_$2.txt"; then
    check "$2: schema after forward == fresh head schema" PASS
  else
    check "$2: schema after forward == fresh head schema" FAIL "see schema_diff_head_$2.txt"
  fi
  if manage "$1" outbox_status --json >/dev/null 2>&1 && manage "$1" job_status --json >/dev/null 2>&1; then
    check "$2: application reads the rolled-forward DB (outbox_status, job_status)" PASS
  else
    check "$2: application reads the rolled-forward DB" FAIL
  fi
}

STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
SERVER="$(admin -d postgres -c 'SHOW server_version')"
echo "== server $SERVER | machine ${ALEEKHAN_MACHINE:-unnamed} | rows $ROWS"

echo "== [0] reference schemas: fresh 0010, 0011, 0018, 0022, 0037, 0043, 0045, 0048, 0050, 0053, 0058, 0905, head"
fresh "${PREFIX}_ref10" && manage "${PREFIX}_ref10" migrate platform_core "$T10" --noinput >/dev/null || { echo "FAIL: ref 0010" >&2; exit 1; }
dump_schema "${PREFIX}_ref10" "$OUT/schema_ref_0010.sql"
fresh "${PREFIX}_ref11" && manage "${PREFIX}_ref11" migrate platform_core "$T11" --noinput >/dev/null || { echo "FAIL: ref 0011" >&2; exit 1; }
dump_schema "${PREFIX}_ref11" "$OUT/schema_ref_0011.sql"
fresh "${PREFIX}_ref18" && manage "${PREFIX}_ref18" migrate platform_core "$T18" --noinput >/dev/null || { echo "FAIL: ref 0018" >&2; exit 1; }
dump_schema "${PREFIX}_ref18" "$OUT/schema_ref_0018.sql"
fresh "${PREFIX}_ref22" && manage "${PREFIX}_ref22" migrate platform_core "$T22" --noinput >/dev/null || { echo "FAIL: ref 0022" >&2; exit 1; }
dump_schema "${PREFIX}_ref22" "$OUT/schema_ref_0022.sql"
fresh "${PREFIX}_ref37" && manage "${PREFIX}_ref37" migrate platform_core "$T37" --noinput >/dev/null || { echo "FAIL: ref 0037" >&2; exit 1; }
dump_schema "${PREFIX}_ref37" "$OUT/schema_ref_0037.sql"
fresh "${PREFIX}_ref43" && manage "${PREFIX}_ref43" migrate platform_core "$T43" --noinput >/dev/null || { echo "FAIL: ref 0043" >&2; exit 1; }
dump_schema "${PREFIX}_ref43" "$OUT/schema_ref_0043.sql"
fresh "${PREFIX}_ref45" && manage "${PREFIX}_ref45" migrate platform_core "$T45" --noinput >/dev/null || { echo "FAIL: ref 0045" >&2; exit 1; }
dump_schema "${PREFIX}_ref45" "$OUT/schema_ref_0045.sql"
fresh "${PREFIX}_ref48" && manage "${PREFIX}_ref48" migrate platform_core "$T48" --noinput >/dev/null || { echo "FAIL: ref 0048" >&2; exit 1; }
dump_schema "${PREFIX}_ref48" "$OUT/schema_ref_0048.sql"
for ref in "$T50" "$T53" "$T58" "$T905"; do  # 06.7: PHASE_05 end state, PHASE_06 guard and integration states; 09.7
  n="${ref:0:4}"; n="${n#00}"
  fresh "${PREFIX}_ref$n" && manage "${PREFIX}_ref$n" migrate platform_core "$ref" --noinput >/dev/null || { echo "FAIL: ref $ref" >&2; exit 1; }
  dump_schema "${PREFIX}_ref$n" "$OUT/schema_ref_${ref:0:4}.sql"
done
fresh "${PREFIX}_head" && manage "${PREFIX}_head" migrate --noinput >/dev/null || { echo "FAIL: ref head" >&2; exit 1; }
dump_schema "${PREFIX}_head" "$OUT/schema_head_fresh.sql"

# ------------------------------------------------------------------------------------------- scenario A
A="${PREFIX}_a"
echo "== [A] data without housekeeping job runs: migrate to head, seed, roll back to 0010, forward"
fresh "$A" && seed "$A" 1 || { echo "FAIL: scenario A seed" >&2; exit 1; }
A_BEFORE="$(counts "$A")"; A_OWNER="$(owner_state "$A")"
A_DISC="$(admin -d "$A" -c "SELECT count(*) FROM platform_outbox_event WHERE delivery_status = 'DISCARDED'")"
echo "A before: $A_BEFORE | owner $A_OWNER | discarded $A_DISC"
if manage "$A" migrate platform_core "$T10" --noinput > "$OUT/rollback_A.log" 2>&1; then
  check "A: migrate down 0018 -> 0010 with synthetic data" PASS
else
  check "A: migrate down 0018 -> 0010 with synthetic data" FAIL "see rollback_A.log"
fi
dump_schema "$A" "$OUT/schema_A_0010.sql"
if diff -u "$OUT/schema_ref_0010.sql" "$OUT/schema_A_0010.sql" > "$OUT/schema_diff_A_0010.txt"; then
  check "A: schema after rollback == fresh 0010 schema" PASS "$(wc -l < "$OUT/schema_ref_0010.sql" | tr -d ' ') lines"
else
  check "A: schema after rollback == fresh 0010 schema" FAIL "see schema_diff_A_0010.txt"
fi
A_AFTER="$(counts "$A")"
if [ "$A_AFTER" = "$A_BEFORE" ]; then check "A: business rows kept by the rollback ($A_AFTER)" PASS; else check "A: business rows kept" FAIL "$A_BEFORE -> $A_AFTER"; fi
dl="$(admin -d "$A" -c "SELECT count(*) FROM platform_outbox_event WHERE payload->>'label' = 'synthetic_drill_discarded' AND delivery_status = 'DEAD_LETTER'")"
if [ "$A_DISC" -ge 1 ] && [ "$dl" = "$A_DISC" ]; then check "A: DISCARDED events are DEAD_LETTER again (0018 reverse)" PASS; else check "A: DISCARDED events are DEAD_LETTER again" FAIL "found $dl"; fi
ov="$(admin -d "$A" -c "SELECT matrix_version FROM platform_role WHERE code = 'owner_admin'")"
if [ "$ov" = "1.0" ]; then check "A: owner_admin back to matrix 1.0 (0017/0015/0014 reversed)" PASS; else check "A: owner_admin back to matrix 1.0" FAIL "found $ov"; fi
left="$(admin -d "$A" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^001[1-8]_'")"
if [ "$left" = "0" ]; then check "A: migrations 0011-0018 unrecorded" PASS; else check "A: migrations 0011-0018 unrecorded" FAIL "$left left"; fi
forward_checks "$A" A
A_OWNER_FWD="$(owner_state "$A")"
if [ "$A_OWNER_FWD" = "$A_OWNER" ]; then check "A: owner_admin matrix/grants restored by forward ($A_OWNER_FWD)" PASS; else check "A: owner grants restored" FAIL "$A_OWNER -> $A_OWNER_FWD"; fi

# ------------------------------------------------------------------------------------------- scenario B
B="${PREFIX}_b"
echo "== [B] data with housekeeping job runs: the 0011 reverse must refuse (PROTECT), DB stays consistent"
fresh "$B" && seed "$B" 0 || { echo "FAIL: scenario B seed" >&2; exit 1; }
B_BEFORE="$(counts "$B")"
if manage "$B" migrate platform_core "$T10" --noinput > "$OUT/rollback_B.log" 2>&1; then
  check "B: rollback below 0011 is refused while job runs exist" FAIL "it was not refused"
elif grep -q "ProtectedError" "$OUT/rollback_B.log"; then
  check "B: rollback below 0011 is refused while job runs exist (PROTECT, by design)" PASS
else
  check "B: rollback below 0011 is refused while job runs exist" FAIL "unexpected error, see rollback_B.log"
fi
state="$(admin -d "$B" -c "SELECT string_agg(name, ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^001[1-8]_'")"
if [ "$state" = "$T11" ]; then check "B: stopped at a consistent state (0011 applied, 0012-0018 reversed)" PASS; else check "B: stopped at a consistent state" FAIL "applied: $state"; fi
dump_schema "$B" "$OUT/schema_B_0011.sql"
if diff -u "$OUT/schema_ref_0011.sql" "$OUT/schema_B_0011.sql" > "$OUT/schema_diff_B_0011.txt"; then
  check "B: schema == fresh 0011 schema" PASS
else
  check "B: schema == fresh 0011 schema" FAIL "see schema_diff_B_0011.txt"
fi
B_AFTER="$(counts "$B")"
if [ "$B_AFTER" = "$B_BEFORE" ]; then check "B: business rows kept ($B_AFTER)" PASS; else check "B: business rows kept" FAIL "$B_BEFORE -> $B_AFTER"; fi
forward_checks "$B" B

# ------------------------------------------------------------------------------------------- scenario C
C="${PREFIX}_c"
echo "== [C] PHASE_01 data, no PHASE_02 business rows: roll back head -> 0027 -> 0018, forward"
fresh "$C" && seed "$C" 1 1 || { echo "FAIL: scenario C seed" >&2; exit 1; }
C_BEFORE="$(counts "$C")"
if manage "$C" migrate platform_core 0027_dec057_matrix_v22 --noinput > "$OUT/rollback_C_0027.log" 2>&1 \
   && manage "$C" migrate platform_core "$T18" --noinput > "$OUT/rollback_C.log" 2>&1; then
  check "C: migrate down 0028 -> 0027 -> 0018 (PHASE_02 schema without business rows)" PASS
else
  check "C: migrate down 0028 -> 0027 -> 0018" FAIL "see rollback_C*.log"
fi
dump_schema "$C" "$OUT/schema_C_0018.sql"
if diff -u "$OUT/schema_ref_0018.sql" "$OUT/schema_C_0018.sql" > "$OUT/schema_diff_C_0018.txt"; then
  check "C: schema after rollback == fresh 0018 schema" PASS "$(wc -l < "$OUT/schema_ref_0018.sql" | tr -d ' ') lines"
else
  check "C: schema after rollback == fresh 0018 schema" FAIL "see schema_diff_C_0018.txt"
fi
C_AFTER="$(counts "$C")"
if [ "$C_AFTER" = "$C_BEFORE" ]; then check "C: PHASE_01 rows kept by the rollback ($C_AFTER)" PASS; else check "C: PHASE_01 rows kept" FAIL "$C_BEFORE -> $C_AFTER"; fi
left02="$(admin -d "$C" -c "SELECT (SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename ~ '^(identity|commercial)_') + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' AND p.proname ~ '^(identity|commercial|phase02)_')")"
if [ "$left02" = "0" ]; then check "C: no PHASE_02 table or function left at 0018" PASS; else check "C: no PHASE_02 table or function left" FAIL "$left02 left"; fi
forward_checks "$C" C

# ------------------------------------------------------------------------------------------- scenario D
D="${PREFIX}_d"
echo "== [D] PHASE_02 data: the 0022 reverse must refuse (PROTECT), DB stays consistent, forward + invariants"
fresh "$D" && seed "$D" 0 0 || { echo "FAIL: scenario D seed" >&2; exit 1; }
D_BEFORE="$(counts02 "$D")"
echo "D before: $D_BEFORE"
if manage "$D" migrate platform_core "$T18" --noinput > "$OUT/rollback_D.log" 2>&1; then
  check "D: rollback below 0022 is refused while PHASE_02 roles are assigned" FAIL "it was not refused"
elif grep -q -E "IntegrityError|ProtectedError" "$OUT/rollback_D.log" && grep -q "platform_role" "$OUT/rollback_D.log"; then
  check "D: rollback below 0022 is refused while PHASE_02 roles are assigned (PROTECT, by design)" PASS
else
  check "D: rollback below 0022 is refused" FAIL "unexpected error, see rollback_D.log"
fi
state="$(admin -d "$D" -c "SELECT string_agg(name, ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(19|2[0-8])_'")"
if [ "$state" = "0019_phase02_identity_commercial_schema,0020_phase02_db_guards,0021_phase02_seed_catalogue,$T22" ]; then
  check "D: stopped at a consistent state (0022 applied, 0023-0028 reversed)" PASS
else
  check "D: stopped at a consistent state" FAIL "applied: $state"
fi
dump_schema "$D" "$OUT/schema_D_0022.sql"
if diff -u "$OUT/schema_ref_0022.sql" "$OUT/schema_D_0022.sql" > "$OUT/schema_diff_D_0022.txt"; then
  check "D: schema == fresh 0022 schema" PASS
else
  check "D: schema == fresh 0022 schema" FAIL "see schema_diff_D_0022.txt"
fi
D_AFTER="$(counts02 "$D")"
if [ "$D_AFTER" = "$D_BEFORE" ]; then check "D: PHASE_02 rows and serial counter kept ($D_AFTER)" PASS; else check "D: PHASE_02 rows kept" FAIL "$D_BEFORE -> $D_AFTER"; fi
forward_checks "$D" D
if (cd "$ROOT" && PGDATABASE="$D" "$PYTHON" ops/backup/drill_verify_phase02.py) > "$OUT/phase02_D_forward.json" 2>&1; then
  check "D: PHASE_02 invariants after forward (gapless serials, versions, snapshots, number counters, imports)" PASS
else
  check "D: PHASE_02 invariants after forward" FAIL "see phase02_D_forward.json"
fi

# ------------------------------------------------------------------------------------------- scenario E
E="${PREFIX}_e"
echo "== [E] PHASE_03 data with a re-queued DXF attempt 2: the 0038 reverse must refuse, DB stays at head"
fresh "$E" && seed "$E" 0 0 0 0 || { echo "FAIL: scenario E seed" >&2; exit 1; }
E_BEFORE="$(counts03 "$E")"
echo "E before: $E_BEFORE"
if manage "$E" migrate platform_core "$T37" --noinput > "$OUT/rollback_E.log" 2>&1; then
  check "E: rollback of 0038 is refused while a second DXF attempt exists" FAIL "it was not refused"
elif grep -q "IntegrityError" "$OUT/rollback_E.log" && grep -q "uq_engineering_dxf_run_input" "$OUT/rollback_E.log"; then
  check "E: rollback of 0038 is refused while a second DXF attempt exists (unique input key, by design; REV-0362)" PASS
else
  check "E: rollback of 0038 is refused" FAIL "unexpected error, see rollback_E.log"
fi
state="$(admin -d "$E" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name = '0038_dec073_dxf_run_retry'")"
if [ "$state" = "1" ]; then check "E: stopped at a consistent state (0038 still applied)" PASS; else check "E: stopped at a consistent state" FAIL "0038 recorded: $state"; fi
E_AFTER="$(counts03 "$E")"
if [ "$E_AFTER" = "$E_BEFORE" ]; then check "E: PHASE_03 rows kept ($E_AFTER)" PASS; else check "E: PHASE_03 rows kept" FAIL "$E_BEFORE -> $E_AFTER"; fi
forward_checks "$E" E
if (cd "$ROOT" && PGDATABASE="$E" "$PYTHON" ops/backup/drill_verify_phase03.py) > "$OUT/phase03_E.json" 2>&1; then
  check "E: PHASE_03 invariants (attempt chain, all-or-nothing runs, golden batch, cliche conflict)" PASS
else
  check "E: PHASE_03 invariants" FAIL "see phase03_E.json"
fi

# ------------------------------------------------------------------------------------------- scenario F
F="${PREFIX}_f"
echo "== [F] PHASE_03 data without a re-queue: 0038 reverses, 0037 refuses (executed runs), forward + invariants"
fresh "$F" && seed "$F" 0 0 0 1 || { echo "FAIL: scenario F seed" >&2; exit 1; }
F_BEFORE="$(counts03 "$F")"
echo "F before: $F_BEFORE"
if manage "$F" migrate platform_core "$T36" --noinput > "$OUT/rollback_F.log" 2>&1; then
  check "F: rollback below 0037 is refused while executed DXF runs reference their job runs" FAIL "it was not refused"
elif grep -q "IntegrityError" "$OUT/rollback_F.log" && grep -q "platform_job_run" "$OUT/rollback_F.log"; then
  check "F: rollback below 0037 is refused while executed DXF runs reference their job runs (FK, by design)" PASS
else
  check "F: rollback below 0037 is refused" FAIL "unexpected error, see rollback_F.log"
fi
state="$(admin -d "$F" -c "SELECT string_agg(name, ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^003[78]_'")"
if [ "$state" = "$T37" ]; then check "F: stopped at a consistent state (0037 applied, 0038 reversed)" PASS; else check "F: stopped at a consistent state" FAIL "applied: $state"; fi
dump_schema "$F" "$OUT/schema_F_0037.sql"
if diff -u "$OUT/schema_ref_0037.sql" "$OUT/schema_F_0037.sql" > "$OUT/schema_diff_F_0037.txt"; then
  check "F: schema == fresh 0037 schema (attempt columns, guard and matrix v3.2 row gone)" PASS
else
  check "F: schema == fresh 0037 schema" FAIL "see schema_diff_F_0037.txt"
fi
F_AFTER="$(counts03 "$F")"
if [ "$F_AFTER" = "$F_BEFORE" ]; then check "F: PHASE_03 rows kept by the 0038 reverse ($F_AFTER)" PASS; else check "F: PHASE_03 rows kept" FAIL "$F_BEFORE -> $F_AFTER"; fi
forward_checks "$F" F
if (cd "$ROOT" && PGDATABASE="$F" VERIFY_EXPECT_RETRY=0 "$PYTHON" ops/backup/drill_verify_phase03.py) > "$OUT/phase03_F_forward.json" 2>&1; then
  check "F: PHASE_03 invariants after forward (every run attempt 1, chain valid, imports, rule)" PASS
else
  check "F: PHASE_03 invariants after forward" FAIL "see phase03_F_forward.json"
fi

# ------------------------------------------------------------------------------------------- scenario G
G="${PREFIX}_g"
echo "== [G] PHASE_04 data with a PROPOSED column map: the 0045 reverse must refuse, DB stays at 0045 (the empty PHASE_05 0050-0046 reverse first)"
fresh "$G" && seed "$G" 0 0 0 0 0 0 0 || { echo "FAIL: scenario G seed" >&2; exit 1; }
G_BEFORE="$(counts04 "$G")"
echo "G before: $G_BEFORE"
if manage "$G" migrate platform_core "$T38" --noinput > "$OUT/rollback_G.log" 2>&1; then
  check "G: rollback of 0045 is refused while a column map exists" FAIL "it was not refused"
elif grep -q "PHASE04_ROLLBACK_REFUSED" "$OUT/rollback_G.log" && grep -q "engineering_bom_import_column_map" "$OUT/rollback_G.log"; then
  check "G: rollback of 0045 is refused while a legacy BOM column map exists (PHASE04_ROLLBACK_REFUSED, by design)" PASS
else
  check "G: rollback of 0045 is refused" FAIL "unexpected error, see rollback_G.log"
fi
state="$(admin -d "$G" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(39|4[0-5])_'")"
if [ "$state" = "7" ]; then check "G: stopped at a consistent state (0039-0045 still applied)" PASS; else check "G: stopped at a consistent state" FAIL "applied PHASE_04 migrations: $state"; fi
dump_schema "$G" "$OUT/schema_G_0045.sql"
if diff -u "$OUT/schema_ref_0045.sql" "$OUT/schema_G_0045.sql" > "$OUT/schema_diff_G_0045.txt"; then
  check "G: schema == fresh 0045 schema (nothing of PHASE_04 half-reversed)" PASS
else
  check "G: schema == fresh 0045 schema" FAIL "see schema_diff_G_0045.txt"
fi
G_AFTER="$(counts04 "$G")"
if [ "$G_AFTER" = "$G_BEFORE" ]; then check "G: PHASE_04 rows kept ($G_AFTER)" PASS; else check "G: PHASE_04 rows kept" FAIL "$G_BEFORE -> $G_AFTER"; fi
forward_checks "$G" G
if (cd "$ROOT" && PGDATABASE="$G" "$PYTHON" ops/backup/drill_verify_phase04.py) > "$OUT/phase04_G.json" 2>&1; then
  check "G: PHASE_04 invariants (read-only source, BOM tree, OPC DAG, append-only observations, dry run only, matrix v4.0)" PASS
else
  check "G: PHASE_04 invariants" FAIL "see phase04_G.json"
fi

# ------------------------------------------------------------------------------------------- scenario H
H="${PREFIX}_h"
echo "== [H] PHASE_04 data without a column map / v4.0 holder: 0045 + 0044 reverse, 0043 refuses, forward + invariants"
fresh "$H" && seed "$H" 0 0 0 0 0 1 1 || { echo "FAIL: scenario H seed" >&2; exit 1; }
H_BEFORE="$(counts04 "$H")"
echo "H before: $H_BEFORE"
if manage "$H" migrate platform_core "$T41" --noinput > "$OUT/rollback_H.log" 2>&1; then
  check "H: rollback below 0043 is refused while PHASE_04 numbers were drawn" FAIL "it was not refused"
elif grep -q "IntegrityError" "$OUT/rollback_H.log" && grep -q "ck_number_counter_kind" "$OUT/rollback_H.log"; then
  check "H: rollback below 0043 is refused while BOM / OPC / study numbers were drawn (counter kind CHECK, by design)" PASS
else
  check "H: rollback below 0043 is refused" FAIL "unexpected error, see rollback_H.log"
fi
state="$(admin -d "$H" -c "SELECT string_agg(name, ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^004[3-5]_'")"
if [ "$state" = "$T43" ]; then check "H: stopped at a consistent state (0043 applied, 0044-0045 reversed)" PASS; else check "H: stopped at a consistent state" FAIL "applied: $state"; fi
dump_schema "$H" "$OUT/schema_H_0043.sql"
if diff -u "$OUT/schema_ref_0043.sql" "$OUT/schema_H_0043.sql" > "$OUT/schema_diff_H_0043.txt"; then
  check "H: schema == fresh 0043 schema (column-map table, release pins gone)" PASS
else
  check "H: schema == fresh 0043 schema" FAIL "see schema_diff_H_0043.txt"
fi
disabled="$(admin -d "$H" -c "SELECT string_agg(code || '=' || is_enabled::text, ',' ORDER BY code) FROM platform_integration_source WHERE code IN ('legacy_bom_xlsx', 'rahkaran_item_list_xlsx')")"
if [ "$disabled" = "legacy_bom_xlsx=false,rahkaran_item_list_xlsx=false" ]; then check "H: both PHASE_04 sources disabled by the 0045 reverse (rows kept)" PASS; else check "H: PHASE_04 sources disabled" FAIL "$disabled"; fi
H_AFTER="$(counts04 "$H")"
if [ "$H_AFTER" = "$H_BEFORE" ]; then check "H: PHASE_04 rows kept by the 0045 / 0044 reverse ($H_AFTER)" PASS; else check "H: PHASE_04 rows kept" FAIL "$H_BEFORE -> $H_AFTER"; fi
forward_checks "$H" H
if (cd "$ROOT" && PGDATABASE="$H" VERIFY_EXPECT_MAP=0 "$PYTHON" ops/backup/drill_verify_phase04.py) > "$OUT/phase04_H_forward.json" 2>&1; then
  check "H: PHASE_04 invariants after forward (sources enabled again, tree, DAG, append-only, no column map)" PASS
else
  check "H: PHASE_04 invariants after forward" FAIL "see phase04_H_forward.json"
fi

# ------------------------------------------------------------------------------------------- scenario I
I="${PREFIX}_i"
echo "== [I] PHASE_05 data with planning input signals / a repair need: 0059-0051 reverse (no PHASE_06 rows), the 0050 reverse must refuse, DB stays at 0050"
fresh "$I" && seed "$I" 0 1 1 0 1 0 0 0 0 0 || { echo "FAIL: scenario I seed" >&2; exit 1; }
I_BEFORE="$(counts05 "$I") $(counts05i "$I")"
echo "I before: $I_BEFORE"
if manage "$I" migrate platform_core "$T45" --noinput > "$OUT/rollback_I.log" 2>&1; then
  check "I: rollback of 0050 is refused while planning input signals / repair needs exist" FAIL "it was not refused"
elif grep -q "PHASE05_INTEGRATION_ROLLBACK_REFUSED" "$OUT/rollback_I.log"; then
  check "I: rollback of 0050 is refused while planning input signals / repair needs exist (PHASE05_INTEGRATION_ROLLBACK_REFUSED, by design)" PASS
else
  check "I: rollback of 0050 is refused" FAIL "unexpected error, see rollback_I.log"
fi
state="$(admin -d "$I" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(4[6-9]|50)_'")"
if [ "$state" = "5" ]; then check "I: stopped at a consistent state (0046-0050 still applied)" PASS; else check "I: stopped at a consistent state" FAIL "applied PHASE_05 migrations: $state"; fi
dump_schema "$I" "$OUT/schema_I_0050.sql"
if diff -u "$OUT/schema_ref_0050.sql" "$OUT/schema_I_0050.sql" > "$OUT/schema_diff_I_0050.txt"; then
  check "I: schema == fresh 0050 schema (PHASE_06 reversed, 0050 nothing half-reversed)" PASS
else
  check "I: schema == fresh 0050 schema" FAIL "see schema_diff_I_0050.txt"
fi
I_AFTER="$(counts05 "$I") $(counts05i "$I")"
if [ "$I_AFTER" = "$I_BEFORE" ]; then check "I: PHASE_05 rows kept ($I_AFTER)" PASS; else check "I: PHASE_05 rows kept" FAIL "$I_BEFORE -> $I_AFTER"; fi
forward_checks "$I" I
if (cd "$ROOT" && PGDATABASE="$I" "$PYTHON" ops/backup/drill_verify_phase05.py) > "$OUT/phase05_I.json" 2>&1; then
  check "I: PHASE_05 invariants (committed version, zero overlap, WHAT_IF never committed, TENTATIVE only, signals / needs, matrix v5.0)" PASS
else
  check "I: PHASE_05 invariants" FAIL "see phase05_I.json"
fi

# ------------------------------------------------------------------------------------------- scenario J
J="${PREFIX}_j"
echo "== [J] PHASE_05 data without signals / v5.0 role holder: 0050 + 0049 reverse, 0048 refuses, forward + invariants"
fresh "$J" && seed "$J" 0 1 1 0 1 0 0 0 1 1 || { echo "FAIL: scenario J seed" >&2; exit 1; }
J_BEFORE="$(counts05 "$J")"
echo "J before: $J_BEFORE"
if manage "$J" migrate platform_core "$T45" --noinput > "$OUT/rollback_J.log" 2>&1; then
  check "J: rollback below 0048 is refused while PHASE_05 rows exist" FAIL "it was not refused"
elif grep -q "PHASE05_ROLLBACK_REFUSED" "$OUT/rollback_J.log"; then
  check "J: rollback below 0048 is refused while PHASE_05 rows / capacity_solve job runs exist (PHASE05_ROLLBACK_REFUSED, by design)" PASS
else
  check "J: rollback below 0048 is refused" FAIL "unexpected error, see rollback_J.log"
fi
state="$(admin -d "$J" -c "SELECT string_agg(name, ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(4[6-9]|50)_'")"
if [ "$state" = "0046_phase05_schema,0047_phase05_db_guards,$T48" ]; then
  check "J: stopped at a consistent state (0048 applied, 0049-0050 reversed)" PASS
else
  check "J: stopped at a consistent state" FAIL "applied: $state"
fi
dump_schema "$J" "$OUT/schema_J_0048.sql"
if diff -u "$OUT/schema_ref_0048.sql" "$OUT/schema_J_0048.sql" > "$OUT/schema_diff_J_0048.txt"; then
  check "J: schema == fresh 0048 schema (integration tables, matrix v5.0 guard bodies gone)" PASS
else
  check "J: schema == fresh 0048 schema" FAIL "see schema_diff_J_0048.txt"
fi
v50="$(admin -d "$J" -c "SELECT (SELECT count(*) FROM platform_permission WHERE matrix_version = '5.0') || '/' || (SELECT count(*) FROM platform_role WHERE code IN ('planning_manager', 'maintenance_officer', 'line_supervisor'))")"
if [ "$v50" = "0/0" ]; then check "J: matrix v5.0 permissions and roles removed by the 0049 reverse" PASS; else check "J: matrix v5.0 removed" FAIL "permissions/roles=$v50"; fi
J_AFTER="$(counts05 "$J")"
if [ "$J_AFTER" = "$J_BEFORE" ]; then check "J: PHASE_05 rows kept by the 0050 / 0049 reverse ($J_AFTER)" PASS; else check "J: PHASE_05 rows kept" FAIL "$J_BEFORE -> $J_AFTER"; fi
forward_checks "$J" J
if (cd "$ROOT" && PGDATABASE="$J" VERIFY_EXPECT_SIGNALS=0 "$PYTHON" ops/backup/drill_verify_phase05.py) > "$OUT/phase05_J_forward.json" 2>&1; then
  check "J: PHASE_05 invariants after forward (matrix v5.0 again, committed version, zero overlap, TENTATIVE only)" PASS
else
  check "J: PHASE_05 invariants after forward" FAIL "see phase05_J_forward.json"
fi

# ------------------------------------------------------------------------------------------- scenario K
K="${PREFIX}_k"
echo "== [K] PHASE_06 data with warehouse input signals: 0059 reverses, the 0058 reverse must refuse, DB stays at 0058"
fresh "$K" && seed "$K" 0 1 1 0 1 0 0 1 0 0 0 0 0 || { echo "FAIL: scenario K seed" >&2; exit 1; }
K_BEFORE="$(counts06 "$K") $(counts06k "$K")"
echo "K before: $K_BEFORE"
if manage "$K" migrate platform_core "$T50" --noinput > "$OUT/rollback_K.log" 2>&1; then
  check "K: rollback of 0058 is refused while warehouse input signals / needs exist" FAIL "it was not refused"
elif grep -q "PHASE06_INTEGRATION_ROLLBACK_REFUSED" "$OUT/rollback_K.log"; then
  check "K: rollback of 0058 is refused while warehouse input signals exist (PHASE06_INTEGRATION_ROLLBACK_REFUSED, by design)" PASS
else
  check "K: rollback of 0058 is refused" FAIL "unexpected error, see rollback_K.log"
fi
state="$(admin -d "$K" -c "SELECT string_agg(substr(name, 1, 4), ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(5[1-9]|6[0-3])_'")"
if [ "$state" = "0051,0052,0053,0054,0055,0056,0057,0058" ]; then
  check "K: stopped at a consistent state (0051-0058 applied, 0059-0063 reversed)" PASS
else
  check "K: stopped at a consistent state" FAIL "applied: $state"
fi
dump_schema "$K" "$OUT/schema_K_0058.sql"
if diff -u "$OUT/schema_ref_0058.sql" "$OUT/schema_K_0058.sql" > "$OUT/schema_diff_K_0058.txt"; then
  check "K: schema == fresh 0058 schema (decision guard trigger gone, nothing half-reversed)" PASS
else
  check "K: schema == fresh 0058 schema" FAIL "see schema_diff_K_0058.txt"
fi
K_AFTER="$(counts06 "$K") $(counts06k "$K")"
if [ "$K_AFTER" = "$K_BEFORE" ]; then check "K: PHASE_06 rows kept ($K_AFTER)" PASS; else check "K: PHASE_06 rows kept" FAIL "$K_BEFORE -> $K_AFTER"; fi
forward_checks "$K" K
if (cd "$ROOT" && PGDATABASE="$K" "$PYTHON" ops/backup/drill_verify_phase06.py) > "$OUT/phase06_K.json" 2>&1; then
  check "K: PHASE_06 invariants (balances = ledger, no negative stock, Rahkaran read-only, sensitive column never stored, maker != checker, signals, matrix v6.0)" PASS
else
  check "K: PHASE_06 invariants" FAIL "see phase06_K.json"
fi

# ------------------------------------------------------------------------------------------- scenario L
L="${PREFIX}_l"
echo "== [L] PHASE_06 builder rows without signals / v6.0 role holder: 0059-0054 reverse, 0053 refuses, forward + invariants"
fresh "$L" && seed "$L" 0 1 1 0 1 0 0 1 0 0 0 1 1 || { echo "FAIL: scenario L seed" >&2; exit 1; }
L_BEFORE="$(counts06 "$L")"
echo "L before: $L_BEFORE"
if manage "$L" migrate platform_core "$T50" --noinput > "$OUT/rollback_L.log" 2>&1; then
  check "L: rollback below 0053 is refused while PHASE_06 rows exist" FAIL "it was not refused"
elif grep -q "PHASE06_ROLLBACK_REFUSED" "$OUT/rollback_L.log"; then
  check "L: rollback below 0053 is refused while PHASE_06 rows exist (PHASE06_ROLLBACK_REFUSED, by design)" PASS
else
  check "L: rollback below 0053 is refused" FAIL "unexpected error, see rollback_L.log"
fi
state="$(admin -d "$L" -c "SELECT string_agg(substr(name, 1, 4), ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(5[1-9]|6[0-3])_'")"
if [ "$state" = "0051,0052,0053" ]; then
  check "L: stopped at a consistent state (0053 applied, 0054-0063 reversed)" PASS
else
  check "L: stopped at a consistent state" FAIL "applied: $state"
fi
dump_schema "$L" "$OUT/schema_L_0053.sql"
if diff -u "$OUT/schema_ref_0053.sql" "$OUT/schema_L_0053.sql" > "$OUT/schema_diff_L_0053.txt"; then
  check "L: schema == fresh 0053 schema (integration tables, matrix v6.0 guard bodies gone)" PASS
else
  check "L: schema == fresh 0053 schema" FAIL "see schema_diff_L_0053.txt"
fi
v60="$(admin -d "$L" -c "SELECT (SELECT count(*) FROM platform_permission WHERE matrix_version = '6.0') || '/' || (SELECT count(*) FROM platform_role WHERE code IN ('warehouse_officer', 'warehouse_manager', 'qa_inspector', 'supply_manager', 'data_integration_officer'))")"
if [ "$v60" = "0/0" ]; then check "L: matrix v6.0 permissions and roles removed by the 0054 reverse" PASS; else check "L: matrix v6.0 removed" FAIL "permissions/roles=$v60"; fi
L_AFTER="$(counts06 "$L")"
if [ "$L_AFTER" = "$L_BEFORE" ]; then check "L: PHASE_06 rows kept by the 0059-0054 reverse ($L_AFTER)" PASS; else check "L: PHASE_06 rows kept" FAIL "$L_BEFORE -> $L_AFTER"; fi
forward_checks "$L" L
if (cd "$ROOT" && PGDATABASE="$L" VERIFY_EXPECT_SIGNALS=0 VERIFY_SCOPE=stock "$PYTHON" ops/backup/drill_verify_phase06.py) > "$OUT/phase06_L_forward.json" 2>&1; then
  check "L: PHASE_06 stock invariants after forward (matrix v6.0 again, balances = ledger, no negative stock)" PASS
else
  check "L: PHASE_06 stock invariants after forward" FAIL "see phase06_L_forward.json"
fi

# ------------------------------------------------------------------------------------------- scenario M
M="${PREFIX}_m"
echo "== [M] PHASE_09 data with deliveries: the 0909 reverse must refuse, DB stays there"
fresh "$M" && seed "$M" 0 1 1 0 1 0 0 1 0 0 1 0 0 0 0 || { echo "FAIL: scenario M seed" >&2; exit 1; }
M_BEFORE="$(counts09 "$M") $(counts09m "$M")"
echo "M before: $M_BEFORE"
if manage "$M" migrate platform_core "$T809" --noinput > "$OUT/rollback_M.log" 2>&1; then
  check "M: rollback of 0909 is refused while serials are in a delivery state" FAIL "it was not refused"
elif grep -q "PHASE09_ROLLBACK_REFUSED: delivery states exist" "$OUT/rollback_M.log"; then
  check "M: rollback of 0909 is refused while serials are in a delivery state (PHASE09_ROLLBACK_REFUSED, by design)" PASS
else
  check "M: rollback of 0909 is refused" FAIL "unexpected error, see rollback_M.log"
fi
state="$(admin -d "$M" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^090[0-9]_'")"
if [ "$state" = "10" ]; then check "M: stopped at a consistent state (0900-0909 still applied, 0910 and 0911 reversed)" PASS; else check "M: stopped at a consistent state" FAIL "applied: $state"; fi
M_AFTER="$(counts09 "$M") $(counts09m "$M")"
if [ "$M_AFTER" = "$M_BEFORE" ]; then check "M: PHASE_09 rows kept ($M_AFTER)" PASS; else check "M: PHASE_09 rows kept" FAIL "$M_BEFORE -> $M_AFTER"; fi
forward_checks "$M" M
if (cd "$ROOT" && PGDATABASE="$M" "$PYTHON" ops/backup/drill_verify_phase09.py) > "$OUT/phase09_M.json" 2>&1; then
  check "M: PHASE_09 invariants (balances = ledger, departures, statuses, second person, masked receiver, no right)" PASS
else
  check "M: PHASE_09 invariants" FAIL "see phase09_M.json"
fi

# ------------------------------------------------------------------------------------------- scenario N
N="${PREFIX}_n"
echo "== [N] PHASE_09 documents and stock without deliveries: 0911-0906 reverse, 0905 refuses, forward + invariants"
fresh "$N" && seed "$N" 0 1 1 0 1 0 0 1 0 0 1 0 0 0 1 || { echo "FAIL: scenario N seed" >&2; exit 1; }
N_BEFORE="$(counts09 "$N")"
echo "N before: $N_BEFORE"
if manage "$N" migrate platform_core "$T809" --noinput > "$OUT/rollback_N.log" 2>&1; then
  check "N: rollback below 0905 is refused while stock rows exist" FAIL "it was not refused"
elif grep -q "PHASE09_ROLLBACK_REFUSED: stock rows exist" "$OUT/rollback_N.log"; then
  check "N: rollback below 0905 is refused while stock rows exist (PHASE09_ROLLBACK_REFUSED, by design)" PASS
else
  check "N: rollback below 0905 is refused" FAIL "unexpected error, see rollback_N.log"
fi
state="$(admin -d "$N" -c "SELECT string_agg(substr(name, 1, 4), ',' ORDER BY name) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^09'")"
if [ "$state" = "0900,0901,0902,0903,0904,0905" ]; then
  check "N: stopped at a consistent state (0905 applied, 0906-0911 reversed)" PASS
else
  check "N: stopped at a consistent state" FAIL "applied: $state"
fi
dump_schema "$N" "$OUT/schema_N_0905.sql"
if diff -u "$OUT/schema_ref_0905.sql" "$OUT/schema_N_0905.sql" > "$OUT/schema_diff_N_0905.txt"; then
  check "N: schema == fresh 0905 schema (delivery tables and the guard bodies of 0907 / 0909 gone)" PASS
else
  check "N: schema == fresh 0905 schema" FAIL "see schema_diff_N_0905.txt"
fi
N_AFTER="$(counts09 "$N")"
if [ "$N_AFTER" = "$N_BEFORE" ]; then check "N: PHASE_09 rows kept by the 0911-0906 reverse ($N_AFTER)" PASS; else check "N: PHASE_09 rows kept" FAIL "$N_BEFORE -> $N_AFTER"; fi
forward_checks "$N" N
if (cd "$ROOT" && PGDATABASE="$N" VERIFY_SCOPE=stock "$PYTHON" ops/backup/drill_verify_phase09.py) > "$OUT/phase09_N_forward.json" 2>&1; then
  check "N: PHASE_09 stock invariants after forward (balances = ledger, no negative stock, second person, no right)" PASS
else
  check "N: PHASE_09 stock invariants after forward" FAIL "see phase09_N_forward.json"
fi

[ "$FAILS" -eq 0 ] && STATUS="PASS"
FINISHED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
COMMIT="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
{
  printf '{\n  "rehearsal": "rollback-to-0010 (PHASE_01), 0028-0027-0018 (PHASE_02), 0038-0037-0036 (PHASE_03), 0045-0038 / 0045-0041 (PHASE_04), 0050-0045 (PHASE_05), 0059-0050 (PHASE_06), 0911-0809 (PHASE_09)",\n  "status": "%s",\n  "started_at": "%s",\n  "finished_at": "%s",\n' "$STATUS" "$STARTED" "$FINISHED"
  printf '  "machine": "%s",\n  "commit": "%s",\n  "server_version": "%s",\n  "synthetic_rows": %s,\n' "${ALEEKHAN_MACHINE:-unnamed}" "$COMMIT" "$SERVER" "$ROWS"
  printf '  "scenario_a_counts": "%s",\n  "scenario_b_counts": "%s",\n' "$A_BEFORE" "$B_BEFORE"
  printf '  "scenario_c_counts": "%s",\n  "scenario_d_counts": "%s",\n' "$C_BEFORE" "$D_BEFORE"
  printf '  "scenario_e_counts": "%s",\n  "scenario_f_counts": "%s",\n' "$E_BEFORE" "$F_BEFORE"
  printf '  "scenario_g_counts": "%s",\n  "scenario_h_counts": "%s",\n' "$G_BEFORE" "$H_BEFORE"
  printf '  "scenario_i_counts": "%s",\n  "scenario_j_counts": "%s",\n' "$I_BEFORE" "$J_BEFORE"
  printf '  "scenario_k_counts": "%s",\n  "scenario_l_counts": "%s",\n' "$K_BEFORE" "$L_BEFORE"
  printf '  "scenario_m_counts": "%s",\n  "scenario_n_counts": "%s",\n' "$M_BEFORE" "$N_BEFORE"
  printf '  "checks": [\n'
  for i in "${!CHECKS[@]}"; do sep=","; [ "$i" -eq $((${#CHECKS[@]} - 1)) ] && sep=""; printf '    %s%s\n' "${CHECKS[$i]}" "$sep"; done
  printf '  ]\n}\n'
} > "$OUT/rehearsal_report.json"
echo "== rehearsal $STATUS (failures: $FAILS)"
[ "$STATUS" = PASS ]
