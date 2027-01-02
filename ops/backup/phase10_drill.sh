#!/usr/bin/env bash
# Backup, restore and rollback of PHASE_10 (10.7) on throw-away databases with SYNTHETIC rows. See docs/ops/PHASE_10_JOBS.md.
#
# 1 backup: database with the roles of ops/db, rows written by the engine (phase10_seed.py), dump by the backup role (the
#   read-only role cannot), no pay value in it, database dropped
# 2 restore into a new database: schema and rows equal; pay decrypts with the right key, not with another or without; the
#   read-only role still sees no pay, no hidden figure and no stored answer
# 3 rollback: down to 0064 and up again without rows (schema equal); refused by 1005, 1004 and 1003 while rows or holders exist
#
# Never touches another database; drops its own databases and roles at the end (trap). The dump is deleted.
# Usage: ops/backup/phase10_drill.sh <output-dir>   Env: libpq PGHOST/PGPORT/PGUSER, PYTHON, PG_BIN, PHASE10_DRILL_PREFIX
set -uo pipefail

OUT="${1:?usage: phase10_drill.sh <output-dir>}"
mkdir -p "$OUT" && OUT="$(cd "$OUT" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
BIN="${PG_BIN:+$PG_BIN/}"
P="${PHASE10_DRILL_PREFIX:-aleekhan_drill_p10}"
case "$P" in *[!a-z0-9_]*) echo "PHASE10_DRILL_PREFIX: [a-z0-9_] only" >&2; exit 2 ;; aleekhan_drill_*|test_*) ;;
  *) echo "PHASE10_DRILL_PREFIX must start with aleekhan_drill_ or test_" >&2; exit 2 ;; esac
for v in PGHOST PGPORT PGUSER; do [ -n "${!v:-}" ] || { echo "missing libpq env $v" >&2; exit 2; }; done
export ALEEKHAN_ENV=test
unset DATABASE_URL || true
SUFFIX="$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
OWNER="aleekhan_p10_owner_$SUFFIX" APP="aleekhan_p10_app_$SUFFIX" RO="aleekhan_p10_ro_$SUFFIX" BACKUP="aleekhan_p10_backup_$SUFFIX"
DBS=("${P}_base" "${P}_head" "${P}_src" "${P}_dst" "${P}_full" "${P}_rows" "${P}_role" "${P}_none")
WORK="$(mktemp -d)"
CHECKS=() FAILS=0

admin() { "${BIN}psql" -X -v ON_ERROR_STOP=1 -qAt "$@"; }
manage() { (cd "$ROOT/backend" && PGDATABASE="$1" "$PYTHON" manage.py "${@:2}"); }
seed() { PGDATABASE="$1" "$PYTHON" "$ROOT/ops/backup/phase10_seed.py" "$2" "$WORK/$2.json"; }
verify() { PGDATABASE="$1" "$PYTHON" "$ROOT/ops/backup/phase10_verify.py" "$2" "$WORK/$3.json"; }
check() {  # name command...
  local name="$1" result=PASS
  shift
  "$@" || { result=FAIL; FAILS=$((FAILS + 1)); }
  echo "$result $name"
  CHECKS+=("  {\"check\": \"$name\", \"result\": \"$result\"}")
}
fails() { ! "$@"; }
full_schema() {  # with owners and rights. A restore writes "= ANY (list of texts)" with the cast at each element: one spelling
  "${BIN}pg_dump" --schema-only -d "$1" | grep -v -E '^\\(un)?restrict ' \
    | sed -E "s/\('([^']*)'::character varying\)::text/'\1'::character varying/g; s/\(ARRAY\[([^]]*)\]\)::text\[\]/ARRAY[\1]/g"
}
schema() { "${BIN}pg_dump" --schema-only --no-owner --no-privileges -d "$1" | grep -v -E '^\\(un)?restrict '; }
applied() { admin -d "$1" -c "SELECT max(name) FROM django_migrations WHERE app = 'platform_core'"; }
new_db() { admin -d postgres -c "DROP DATABASE IF EXISTS $1 WITH (FORCE)" -c "CREATE DATABASE $1 TEMPLATE ${2:-template0}" 2>/dev/null; }
dump_is_clean() {  # dump: it can be read to its end, and no entered pay value is in it
  "${BIN}pg_restore" -f "$WORK/dump.sql" "$1" && "$PYTHON" "$ROOT/ops/backup/phase10_dump_scan.py" "$WORK/dump.sql" "$WORK/full.json" "$WORK/cipher"
}
dump_as() { PGOPTIONS="-c role=$1" "${BIN}pg_dump" -Fc -d "${3:-$SRC}" -f "$2"; }  # role file database
backup_role() { admin -d postgres -v db="$1" -v owner="$OWNER" -v backup="$BACKUP" -f "$ROOT/ops/db/backup_role.sql"; }
backup_writes_nothing() {  # database: refused by privilege, not only by the read-only setting
  local sql
  for sql in "UPDATE hr_pay_record SET id = id" "DELETE FROM hr_pay_access_log" "CREATE TABLE p10_x (id integer)" \
    "CREATE TEMP TABLE p10_x (id integer)" "SELECT lo_create(0)" "SELECT count(*) FROM pg_authid"; do
    case "$(PGOPTIONS="-c role=$BACKUP" admin -d "$1" -c "$sql" 2>&1)" in
      *"permission denied"*) ;;
      *) echo "allowed or fails otherwise: $sql"; return 1 ;;
    esac
  done
}
readonly_dump_is_refused() {
  local err
  err="$(dump_as "$RO" "$WORK/ro.dump" 2>&1)" && return 1
  case "$err" in *"permission denied for"*) ;; *) echo "$err"; return 1 ;; esac
}
fingerprint() {  # rows and content of every table, state of every trigger
  local t
  for t in $(admin -d "$1" -c "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"); do
    admin -d "$1" -c "SELECT '$t', count(*), md5(coalesce(string_agg(x::text, E'\n' ORDER BY x::text), '')) FROM public.\"$t\" x" || return 1
  done
  admin -d "$1" -c "SELECT 'triggers', count(*), md5(string_agg(tgrelid::regclass || tgname || tgenabled::text, ',' ORDER BY tgrelid::regclass::text, tgname)) FROM pg_trigger WHERE NOT tgisinternal"
}
kept() {  # what a refused way back must not change. The label of 1011 goes with its column: 1011 is undone before 1005 refuses;
  # so is 1012, with its table, which has to be empty, and 1014 with the operation of a time line (a line with a group refuses)
  fingerprint "$1" | grep -E '^(costing|hr|analytics|platform_audit)_' | grep -vE '^(costing_estimate(_line)?[|]|hr_pay_change_cancellation[|]0[|])'
  for t in costing_estimate costing_estimate_line; do
    admin -d "$1" -c "SELECT '$t', count(*), md5(string_agg((to_jsonb(x) - 'estimated_time' - 'opc_operation_id' - 'style_time_group_id')::text, E'\n' ORDER BY x.id)) FROM $t x" || return 1
  done
}
CLOSED="costing_estimate costing_estimate_line costing_quote_revision costing_rate_revision hr_labour_rate_run
  hr_labour_rate_run_input hr_pay_access_log hr_pay_change_cancellation hr_pay_change_decision hr_pay_change_request hr_pay_record
  hr_pay_record_period_v platform_idempotency_record"
no_pay_for() {  # database role: refused by privilege on pay, labour rate runs, hidden figures and stored answers
  local t n=0
  for t in $(admin -d "$1" -c "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'v') AND (relname ~ '^hr_(pay|labour_rate)' OR relname IN ('$(echo $CLOSED | sed "s/ /','/g")'))"); do
    n=$((n + 1))
    case "$(PGOPTIONS="-c role=$2" admin -d "$1" -c "SELECT count(*) FROM $t" 2>&1)" in
      *"permission denied for"*"$t"*) ;;
      *) echo "$t is readable or fails otherwise"; return 1 ;;
    esac
  done
  [ "$n" -ge "$(echo $CLOSED | wc -w)" ]  # all of them exist and were tried
}
refuses() {  # database target message head: the rollback stops there with this message
  ! manage "$1" migrate platform_core "$2" --noinput >"$OUT/rollback_$1.log" 2>&1 \
    && grep -q "$3" "$OUT/rollback_$1.log" && [ "$(applied "$1")" = "$4" ]
}
forward() { manage "$1" migrate --noinput >/dev/null && manage "$1" migrate --check >/dev/null && schema "$1" | diff -q "$WORK/head.sql" - >/dev/null; }
cleanup() {
  local x
  for x in "${DBS[@]}"; do admin -d postgres -c "DROP DATABASE IF EXISTS $x WITH (FORCE)" >/dev/null 2>&1 || echo "WARN: $x not dropped" >&2; done
  for x in "$APP" "$RO" "$BACKUP" "$OWNER"; do admin -d postgres -c "DROP ROLE IF EXISTS $x" >/dev/null 2>&1 || echo "WARN: role not dropped" >&2; done
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "== server $(admin -d postgres -c 'SHOW server_version')"
for db in "${DBS[@]}"; do admin -d postgres -c "DROP DATABASE IF EXISTS $db WITH (FORCE)" 2>/dev/null; done
SRC="${P}_src" DST="${P}_dst"

echo "== 1 backup"
new_db "$SRC" && admin -d postgres -v db="$SRC" -v owner="$OWNER" -v app="$APP" -v ro="$RO" -f "$ROOT/ops/db/roles.sql" >/dev/null || exit 1
backup_role "$SRC" || exit 1
(export PGOPTIONS="-c role=$OWNER"; manage "$SRC" migrate --noinput) >/dev/null || exit 1
admin -d "$SRC" -v app="$APP" -v ro="$RO" -c "SET ROLE $OWNER" -f "$ROOT/ops/db/grants.sql" || exit 1
(export PGOPTIONS="-c role=$APP"; seed "$SRC" full) || exit 1
check "rows of the source are right" verify "$SRC" right full
fingerprint "$SRC" >"$OUT/before.txt" && full_schema "$SRC" >"$WORK/before.sql" || exit 1
admin -d "$SRC" -c "SELECT encode(salary_value_encrypted, 'hex') FROM hr_pay_record" >"$WORK/cipher" || exit 1
check "a dump with the read-only role stops with an error" readonly_dump_is_refused
check "the backup role takes the dump" dump_as "$BACKUP" "$WORK/dump"
[ -s "$WORK/dump" ] || exit 1
check "the backup role writes nothing and reads no password hash" backup_writes_nothing "$SRC"
sum="$(sha256sum <"$WORK/dump")"
check "no entered pay value is in the dump, as text or in hex" dump_is_clean "$WORK/dump"
# the search must be able to fail: on a damaged dump, and on a value planted in a binary column
head -c "$(($(wc -c <"$WORK/dump") / 2))" "$WORK/dump" >"$WORK/damaged"
check "the search refuses a damaged dump" fails dump_is_clean "$WORK/damaged" 2>/dev/null
"${BIN}pg_restore" -f "$WORK/planted.sql" "$WORK/dump" || exit 1
"$PYTHON" -c 'import json,sys; print("\\\\x" + next(iter(json.load(open(sys.argv[1]))["pay"].values())).encode().hex())' "$WORK/full.json" >>"$WORK/planted.sql"
check "the search finds a planted value" fails "$PYTHON" "$ROOT/ops/backup/phase10_dump_scan.py" "$WORK/planted.sql" "$WORK/full.json" "$WORK/cipher"
admin -d postgres -c "DROP DATABASE $SRC WITH (FORCE)" || exit 1

echo "== 2 restore"
start="$(date +%s%3N)"
check "the dump is unchanged" test "$sum" = "$(sha256sum <"$WORK/dump")"
new_db "$DST"
check "pg_restore" "${BIN}pg_restore" --single-transaction --exit-on-error -d "$DST" "$WORK/dump"
echo "restore: $(($(date +%s%3N) - start)) ms, dump $(wc -c <"$WORK/dump") bytes"
fingerprint "$DST" >"$OUT/after.txt"
check "all rows are equal" diff "$OUT/before.txt" "$OUT/after.txt"
full_schema "$DST" >"$WORK/after.sql"
same_schema() { grep -q "CREATE FUNCTION public.phase10_pay_record_guard" "$WORK/after.sql" && diff "$WORK/before.sql" "$WORK/after.sql" >"$OUT/schema_diff.txt"; }
check "the schema is equal: tables, indexes, constraints, views, functions, triggers, owners, rights" same_schema
echo "schema: $(wc -l <"$WORK/after.sql") lines compared"
check "migrate --check" manage "$DST" migrate --check
check "right key: rules hold and pay decrypts to the entered values" verify "$DST" right full
check "wrong key: nothing decrypts, no wrong value" verify "$DST" wrong full
check "missing key: nothing decrypts" verify "$DST" missing full
check "read-only role before grants.sql runs again: refused on pay, labour rate runs, hidden figures, stored answers" no_pay_for "$DST" "$RO"
admin -d "$DST" -v app="$APP" -v ro="$RO" -f "$ROOT/ops/db/grants.sql"
check "nor after it" no_pay_for "$DST" "$RO"
(export PGOPTIONS="-c role=$APP"; manage "$DST" run_phase10_jobs) >"$OUT/jobs.json"
check "the jobs run on the restored database" test $? = 0
echo "NOTE: PUBLIC may connect to the restored database: $(admin -d postgres -c "SELECT has_database_privilege('public', '$DST', 'CONNECT')"); app role by itself: $(admin -d postgres -c "SELECT coalesce(datacl::text, '') LIKE '%$APP=%' FROM pg_database WHERE datname = '$DST'")"
lost="$(admin -d postgres -c "SELECT count(*) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase WHERE d.datname = '$DST'")"
echo "NOTE: settings of the roles in the restored database (statement_timeout, read-only): $lost of 2 roles; pg_dump does not carry them"
# rights on the database itself, as in BACKUP_RESTORE.md section 4: pg_dump does not carry them
admin -d postgres -c "ALTER DATABASE $DST OWNER TO $OWNER" -c "REVOKE ALL ON DATABASE $DST FROM PUBLIC" -c "GRANT CONNECT ON DATABASE $DST TO $OWNER, $APP, $RO" || exit 1
second_database() { backup_role "$DST" && dump_as "$BACKUP" "$WORK/second.dump" "$DST" && "${BIN}pg_restore" -l "$WORK/second.dump" >/dev/null; }
check "backup_role.sql for a second database with the same role, and a dump of it" second_database
check "there too the backup role writes nothing" backup_writes_nothing "$DST"

echo "== 3 rollback"
BASE="${P}_base"
new_db "$BASE" && manage "$BASE" migrate platform_core 0064 --noinput >/dev/null && schema "$BASE" >"$WORK/base.sql" || exit 1
new_db "${P}_head" && manage "${P}_head" migrate --noinput >/dev/null && schema "${P}_head" >"$WORK/head.sql" || exit 1
for m in full rows role none; do new_db "${P}_$m" "${P}_head" || exit 1; done
for m in full rows role; do seed "${P}_$m" "$m" || exit 1; done
kept "${P}_full" >"$WORK/full_before.txt"
check "no rows: down to 0064" manage "${P}_none" migrate platform_core 0064 --noinput
schema "${P}_none" >"$WORK/none.sql"
check "the schema is that of a new 0064" diff -q "$WORK/base.sql" "$WORK/none.sql"
check "up again: the schema is that of a new head" forward "${P}_none"
check "labour rate run or overhead line: 1005 refuses, 1006 is gone" refuses "${P}_full" 0064 PHASE10_LABOUR_ROLLBACK_REFUSED 1005_phase10_labour_overhead
kept "${P}_full" >"$WORK/full_after.txt"
check "no row of PHASE_10 and no audit row is lost (the label of estimated times is, with 1011, and the operation of a time line, with 1014)" diff "$WORK/full_before.txt" "$WORK/full_after.txt"
check "a person holds a new role: 1004 refuses" refuses "${P}_role" 0064 PHASE10_MATRIX_ROLLBACK_REFUSED 1004_phase10_matrix_v100
check "other rows: 1003 refuses" refuses "${P}_rows" 0064 PHASE10_ROLLBACK_REFUSED 1003_phase10_rollback_guard
for m in full role rows; do check "after the refusal, $m: up again to head" forward "${P}_$m"; done
check "after the refusal pay still decrypts" verify "${P}_full" right full
check "the job types are back" manage "${P}_full" run_phase10_jobs

{ echo "{\"drill\": \"phase10\", \"failed\": $FAILS, \"checks\": ["; (IFS=$'\n'; echo "${CHECKS[*]}" | sed '$!s/$/,/'); echo "]}"; } >"$OUT/phase10_drill.json"
echo "== phase10 drill: passed=$((${#CHECKS[@]} - FAILS)) failed=$FAILS"
[ "$FAILS" -eq 0 ]
