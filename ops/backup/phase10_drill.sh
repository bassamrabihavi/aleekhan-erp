#!/usr/bin/env bash
# Backup, restore and rollback of PHASE_10 (10.7) on throw-away databases with SYNTHETIC rows. See docs/ops/PHASE_10_JOBS.md.
#
# 1 backup: database with the three roles of ops/db, rows written by the engine (phase10_seed.py), dump, database dropped
# 2 restore into a new database: rows, triggers and migrations equal; pay decrypts with the right key, not with another or
#   without; the read-only role still sees no pay
# 3 rollback: down to 0057 and up again without rows (schema equal); refused by 1005, 1004 and 1003 while rows or holders exist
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
OWNER="aleekhan_p10_owner_$SUFFIX" APP="aleekhan_p10_app_$SUFFIX" RO="aleekhan_p10_ro_$SUFFIX"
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
schema() { "${BIN}pg_dump" --schema-only --no-owner --no-privileges -d "$1" | grep -v -E '^\\(un)?restrict '; }
applied() { admin -d "$1" -c "SELECT max(name) FROM django_migrations WHERE app = 'platform_core'"; }
new_db() { admin -d postgres -c "DROP DATABASE IF EXISTS $1 WITH (FORCE)" -c "CREATE DATABASE $1 TEMPLATE ${2:-template0}" 2>/dev/null; }
fingerprint() {  # rows and content of every table, triggers, functions
  local t
  for t in $(admin -d "$1" -c "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"); do
    admin -d "$1" -c "SELECT '$t', count(*), md5(coalesce(string_agg(x::text, E'\n' ORDER BY x::text), '')) FROM public.\"$t\" x" || return 1
  done
  admin -d "$1" -c "SELECT 'triggers', count(*), md5(string_agg(tgrelid::regclass || tgname || tgenabled::text, ',' ORDER BY tgrelid::regclass::text, tgname)) FROM pg_trigger WHERE NOT tgisinternal"
}
no_pay_for() {  # database role: refused on every pay table and view, by privilege
  local t n=0
  for t in $(admin -d "$1" -c "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'v') AND relname ~ '^hr_(pay|labour_rate)'"); do
    n=$((n + 1))
    case "$(PGOPTIONS="-c role=$2" admin -d "$1" -c "SELECT count(*) FROM $t" 2>&1)" in
      *"permission denied for"*"$t"*) ;;
      *) echo "$t is readable or fails otherwise"; return 1 ;;
    esac
  done
  [ "$n" -ge 7 ]
}
refuses() {  # database target message head: the rollback stops there with this message
  ! manage "$1" migrate platform_core "$2" --noinput >"$OUT/rollback_$1.log" 2>&1 \
    && grep -q "$3" "$OUT/rollback_$1.log" && [ "$(applied "$1")" = "$4" ]
}
forward() { manage "$1" migrate --noinput >/dev/null && manage "$1" migrate --check >/dev/null && schema "$1" | diff -q "$WORK/head.sql" - >/dev/null; }
cleanup() {
  local x
  for x in "${DBS[@]}"; do admin -d postgres -c "DROP DATABASE IF EXISTS $x WITH (FORCE)" >/dev/null 2>&1 || echo "WARN: $x not dropped" >&2; done
  for x in "$APP" "$RO" "$OWNER"; do admin -d postgres -c "DROP ROLE IF EXISTS $x" >/dev/null 2>&1 || echo "WARN: role not dropped" >&2; done
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "== server $(admin -d postgres -c 'SHOW server_version')"
for db in "${DBS[@]}"; do admin -d postgres -c "DROP DATABASE IF EXISTS $db WITH (FORCE)" 2>/dev/null; done
SRC="${P}_src" DST="${P}_dst"

echo "== 1 backup"
new_db "$SRC" && admin -d postgres -v db="$SRC" -v owner="$OWNER" -v app="$APP" -v ro="$RO" -f "$ROOT/ops/db/roles.sql" >/dev/null || exit 1
(export PGOPTIONS="-c role=$OWNER"; manage "$SRC" migrate --noinput) >/dev/null || exit 1
admin -d "$SRC" -v app="$APP" -v ro="$RO" -c "SET ROLE $OWNER" -f "$ROOT/ops/db/grants.sql" || exit 1
(export PGOPTIONS="-c role=$APP"; seed "$SRC" full) || exit 1
check "rows of the source are right" verify "$SRC" right full
fingerprint "$SRC" >"$OUT/before.txt" || exit 1
"${BIN}pg_dump" -Fc -d "$SRC" -f "$WORK/dump" || exit 1
sum="$(sha256sum <"$WORK/dump")"
for value in $("$PYTHON" -c 'import json,sys; print(*json.load(open(sys.argv[1]))["pay"].values())' "$WORK/full.json"); do
  check "an entered pay value is not in the dump" bash -c "! ${BIN}pg_restore -f - '$WORK/dump' | grep -q '$value'"
done
admin -d postgres -c "DROP DATABASE $SRC WITH (FORCE)" || exit 1

echo "== 2 restore"
start="$(date +%s%3N)"
check "the dump is unchanged" test "$sum" = "$(sha256sum <"$WORK/dump")"
new_db "$DST"
check "pg_restore" "${BIN}pg_restore" --single-transaction --exit-on-error -d "$DST" "$WORK/dump"
echo "restore: $(($(date +%s%3N) - start)) ms, dump $(wc -c <"$WORK/dump") bytes"
fingerprint "$DST" >"$OUT/after.txt"
check "all rows, triggers and functions are equal" diff "$OUT/before.txt" "$OUT/after.txt"
check "migrate --check" manage "$DST" migrate --check
check "right key: rules hold and pay decrypts to the entered values" verify "$DST" right full
check "wrong key: nothing decrypts, no wrong value" verify "$DST" wrong full
check "missing key: nothing decrypts" verify "$DST" missing full
check "the read-only role sees no pay before grants.sql runs again" no_pay_for "$DST" "$RO"
admin -d "$DST" -v app="$APP" -v ro="$RO" -f "$ROOT/ops/db/grants.sql"
check "nor after it" no_pay_for "$DST" "$RO"
(export PGOPTIONS="-c role=$APP"; manage "$DST" run_phase10_jobs) >"$OUT/jobs.json"
check "the jobs run on the restored database" test $? = 0
lost="$(admin -d postgres -c "SELECT count(*) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase WHERE d.datname = '$DST'")"
echo "NOTE: settings of the roles in the restored database (statement_timeout, read-only): $lost of 2 roles; pg_dump does not carry them"

echo "== 3 rollback"
BASE="${P}_base"
new_db "$BASE" && manage "$BASE" migrate platform_core 0057 --noinput >/dev/null && schema "$BASE" >"$WORK/base.sql" || exit 1
new_db "${P}_head" && manage "${P}_head" migrate --noinput >/dev/null && schema "${P}_head" >"$WORK/head.sql" || exit 1
for m in full rows role none; do new_db "${P}_$m" "${P}_head" || exit 1; done
for m in full rows role; do seed "${P}_$m" "$m" || exit 1; done
fingerprint "${P}_full" | grep -E '^(costing|hr|analytics|platform_audit)_' >"$WORK/full_before.txt"
check "no rows: down to 0057" manage "${P}_none" migrate platform_core 0057 --noinput
schema "${P}_none" >"$WORK/none.sql"
check "the schema is that of a new 0057" diff -q "$WORK/base.sql" "$WORK/none.sql"
check "up again: the schema is that of a new head" forward "${P}_none"
check "labour rate run or overhead line: 1005 refuses, 1006 is gone" refuses "${P}_full" 0057 PHASE10_LABOUR_ROLLBACK_REFUSED 1005_phase10_labour_overhead
fingerprint "${P}_full" | grep -E '^(costing|hr|analytics|platform_audit)_' >"$WORK/full_after.txt"
check "no row of PHASE_10 and no audit row is lost" diff "$WORK/full_before.txt" "$WORK/full_after.txt"
check "a person holds a new role: 1004 refuses" refuses "${P}_role" 0057 PHASE10_MATRIX_ROLLBACK_REFUSED 1004_phase10_matrix_v100
check "other rows: 1003 refuses" refuses "${P}_rows" 0057 PHASE10_ROLLBACK_REFUSED 1003_phase10_rollback_guard
for m in full role rows; do check "after the refusal, $m: up again to head" forward "${P}_$m"; done
check "after the refusal pay still decrypts" verify "${P}_full" right full
check "the job types are back" manage "${P}_full" run_phase10_jobs

{ echo "{\"drill\": \"phase10\", \"failed\": $FAILS, \"checks\": ["; (IFS=$'\n'; echo "${CHECKS[*]}" | sed '$!s/$/,/'); echo "]}"; } >"$OUT/phase10_drill.json"
echo "== phase10 drill: passed=$((${#CHECKS[@]} - FAILS)) failed=$FAILS"
[ "$FAILS" -eq 0 ]
