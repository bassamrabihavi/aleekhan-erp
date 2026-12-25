#!/usr/bin/env bash
# Backup / restore drill (PHASE_00 / 00.7; DEC-004 RPO 1 h / RTO 4 h; DEC-045 A: first drill in a local test
# environment). See docs/ops/BACKUP_RESTORE.md.
#
#   1. create throw-away source DB, migrate, seed SYNTHETIC labelled rows (ops/backup/drill_seed.py)
#   2. fingerprint: row count + md5 of every public table, applied migrations, trigger states
#   3. pg_dump -Fc  -> sha256 + size of the dump
#   4. drop the source DB (simulated loss)
#   5. verify the dump sha256 again, pg_restore --single-transaction --exit-on-error into a NEW database
#   6. verify: fingerprint identical, `migrate --check` clean, audit append-only trigger still enforced
#   7. drop everything (trap), write drill_report.json + drill_report.md into <output-dir>
#
# PHASE_02 / 02.7: the seed also writes PHASE_02 rows (orders, serials, snapshots, versions, an applied change
# request, number counters, an APPLIED Planning import and a failed apply); ops/backup/drill_verify_phase02.py
# runs before the dump and after the restore - same counts, and the gapless serial counter / version /
# snapshot / number-counter invariants hold; migrations 0019-0028 are recorded; job_status still reports the
# failed apply (IMPORT_APPLY_FAILED).
#
# PHASE_03 / 03.7: the seed also writes PHASE_03 rows (tracker + cliche imports, an ACTIVE die-code rule with its
# golden batch, DXF extraction runs executed by the job runner incl. a FAILED run re-queued as attempt 2);
# ops/backup/drill_verify_phase03.py runs before the dump and after the restore - same counts, and the attempt
# chain / all-or-nothing publication / golden-batch / cliche-conflict invariants hold; migrations 0029-0038 are
# recorded; job_status still sees the queued attempt 2 (dxf_extraction).
#
# PHASE_04 / 04.7: the seed also writes PHASE_04 rows through the engine (an APPLIED Rahkaran item import, an
# APPROVED multilevel BOM, an APPROVED OPC DAG, a time study with raw observations + a correction, a legacy BOM
# dry run with a PROPOSED column map); ops/backup/drill_verify_phase04.py runs before the dump and after the
# restore - same counts, and the read-only source / tree / DAG / append-only / dry-run-only / matrix v4.0
# invariants hold; migrations 0039-0045 are recorded; job_status still sees the column map awaiting decision.
#
# PHASE_05 / 05.7: the seed also writes PHASE_05 rows through the engine (a released synthetic order, an approved
# OPC with published synthetic standards, a line with an APPROVED calendar, a roster entry, a machine, a program
# version, a COMMIT_CANDIDATE run solved, approved by a second person and applied, an absence, a downtime, the
# planning input signals and an OPEN repair need); ops/backup/drill_verify_phase05.py runs before the dump and
# after the restore - same counts, and the zero-overlap / WHAT_IF-never-committed / TENTATIVE-only / maker-checker
# / minimal-roster / matrix v5.0 invariants hold; migrations 0046-0050 are recorded; job_status still reads the
# capacity_solve block (no lost input, open repair needs visible).
#
# PHASE_06 / 06.7: the seed also writes PHASE_06 rows (an approved import profile, a synthetic Rahkaran stock
# workbook imported through the retry path - VALIDATED batch, raw cells without the price column, a STAGED
# snapshot, a conflict item -, a location tree, two received lots, a move, a QA hold, a blind cycle count approved
# by another person, the warehouse input signals of the 06.6 consumer); ops/backup/drill_verify_phase06.py runs
# before the dump and after the restore - same counts, and the ledger = balances / no negative stock / Rahkaran
# read-only / one batch per file / sensitive column never stored / maker != checker / matrix v6.0 invariants
# hold; migrations 0051-0059 are recorded; job_status still reads the warehouse_inputs block (no lost input, no
# import failure).
#
# PHASE_11 / 11.7 (preparatory): the seed also writes one PHASE_11 life (ops/backup/drill_phase11.py: a rule and a
# layout published and put back by a second person, field values, a simulation, a question of the assistant through
# the scripted test provider, a note, a secret of the second factor). The texts are sealed with the key of the month in
# a key directory of this run, the secret with a random data key that exists only in its environment: neither is
# printed or part of the dump. ops/backup/drill_verify_phase11.py runs
# before the dump and after the restore; migrations 1101-1104 are recorded; the dump holds no text of a person and no
# key; after the restore the texts open only with that key directory; the restored copy still holds texts that the live
# system would have deleted, and one run of run_ai_retention deletes them again. Then the key of the month is destroyed
# by the same command and the SAME dump is restored once more: its texts stay closed, the lists name them, the second
# factor still opens (docs/ops/BACKUP_RESTORE.md, section 12).
#
# Connection: libpq env (PGHOST/PGPORT/PGUSER/PGPASSWORD or ~/.pgpass); the password is never printed. The
# dump holds only synthetic rows and is written to a temporary work dir that is deleted at the end (it is
# never placed in the repository); only its sha256 and size are reported.
#
# Usage: ops/backup/drill.sh <output-dir>
# Env:   PG_BIN, PYTHON (default repo .venv python), DRILL_ROWS (default 500), DRILL_PREFIX (default
#        aleekhan_drill), ALEEKHAN_MACHINE (label in the report)
set -uo pipefail

OUT="${1:?usage: drill.sh <output-dir>}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PSQL="${PG_BIN:+$PG_BIN/}psql"
PG_DUMP="${PG_BIN:+$PG_BIN/}pg_dump"
PG_RESTORE="${PG_BIN:+$PG_BIN/}pg_restore"
PREFIX="${DRILL_PREFIX:-aleekhan_drill}"
ROWS="${DRILL_ROWS:-500}"
case "$PREFIX" in aleekhan_drill*|test_aleekhan_drill*) ;; *) echo "DRILL_PREFIX must start with aleekhan_drill or test_aleekhan_drill" >&2; exit 2 ;; esac
case "$PREFIX$ROWS" in *[!a-z0-9_]*) echo "DRILL_PREFIX/DRILL_ROWS: [a-z0-9_] only" >&2; exit 2 ;; esac
SRC="${PREFIX}_src"
DST="${PREFIX}_restored"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/Scripts/python.exe" ]; then PYTHON="$ROOT/.venv/Scripts/python.exe"; else PYTHON="$ROOT/.venv/bin/python"; fi
fi
for v in PGHOST PGPORT PGUSER; do
  if [ -z "${!v:-}" ]; then echo "missing libpq env $v (load the test DB env first)" >&2; exit 2; fi
done
export ALEEKHAN_ENV=test
unset DATABASE_URL || true
# 11.7: the data key of this run. Only in the environment, like the secret store of a server.
drill_key() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }
export ALEEKHAN_DATA_KEYS="drill-1:$(drill_key)" ALEEKHAN_DATA_KEY_CURRENT="drill-1"

WORK="$(mktemp -d)"
# 11.7: the key directory of the assistant, never beside the dump; deleted with the work dir of this run
export ALEEKHAN_AI_KEY_DIR="$WORK/ai-keys"
mkdir -m 0700 "$ALEEKHAN_AI_KEY_DIR" || exit 1
unset ALEEKHAN_DOCUMENT_STORAGE_ROOT || true
DUMP="$WORK/drill.dump"
STATUS="FAIL"
CHECKS=()
FAILS=0

# psql on Windows writes CRLF; strip CR so values compare equal (pipefail keeps psql's exit status)
admin() { "$PSQL" -X -v ON_ERROR_STOP=1 -qAt "$@" | tr -d '\015'; }
ms() { date +%s%3N; }
check() {  # name PASS|FAIL detail
  [ "$2" = PASS ] || FAILS=$((FAILS + 1))
  printf '%-4s %s%s\n' "$2" "$1" "${3:+  ($3)}"
  CHECKS+=("{\"check\": \"$1\", \"result\": \"$2\"}")
}
cleanup() {
  echo "== cleanup: drop $SRC, $DST; delete work dir"
  for d in "$SRC" "$DST"; do
    admin -d postgres -c "DROP DATABASE IF EXISTS $d WITH (FORCE)" >/dev/null 2>&1 || echo "WARN: drop $d failed" >&2
  done
  rm -rf "$WORK"
}
trap cleanup EXIT

fingerprint() {  # db -> stdout lines "table rows md5"; returns non-zero on any query error
  local db="$1" t tables
  tables="$(admin -d "$db" -c "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")" || return 1
  [ -n "$tables" ] || return 1
  for t in $tables; do
    admin -d "$db" -c "SELECT '$t', count(*), md5(coalesce(string_agg(x::text, E'\n' ORDER BY x::text), '')) FROM public.\"$t\" x" | tr '|' ' '
    [ "${PIPESTATUS[0]}" -eq 0 ] || return 1
  done
  echo "triggers $(admin -d "$db" -c "SELECT string_agg(c.relname || '.' || t.tgname || '=' || t.tgenabled::text, ',' ORDER BY c.relname, t.tgname) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid WHERE NOT t.tgisinternal")"
  echo "functions $(admin -d "$db" -c "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'")"
}
manage() { (cd "$ROOT/backend" && PGDATABASE="$1" "$PYTHON" manage.py "${@:2}"); }

T0="$(ms)"
STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
SERVER="$(admin -d postgres -c 'SHOW server_version')"
DUMP_VERSION="$("$PG_DUMP" --version)"
echo "== server $SERVER | $DUMP_VERSION | machine ${ALEEKHAN_MACHINE:-unnamed} | rows $ROWS"

echo "== [1] create + migrate + seed $SRC"
admin -d postgres -c "DROP DATABASE IF EXISTS $SRC WITH (FORCE)" >/dev/null 2>&1
admin -d postgres -c "DROP DATABASE IF EXISTS $DST WITH (FORCE)" >/dev/null 2>&1
admin -d postgres -c "CREATE DATABASE $SRC ENCODING 'UTF8' TEMPLATE template0" >/dev/null || exit 1
manage "$SRC" migrate --noinput >/dev/null || { echo "FAIL: migrate" >&2; exit 1; }
(cd "$ROOT" && PGDATABASE="$SRC" DRILL_PHASE11=1 "$PYTHON" ops/backup/drill_seed.py "$ROWS") || { echo "FAIL: seed" >&2; exit 1; }

echo "== [1b] PHASE_02 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase02.py) > "$OUT/phase02_before.json" 2>"$WORK/verify_before.err"   || { echo "FAIL: PHASE_02 invariants of the source"; cat "$OUT/phase02_before.json"; }
cat "$OUT/phase02_before.json"

echo "== [1c] PHASE_03 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase03.py) > "$OUT/phase03_before.json" 2>"$WORK/verify03_before.err"   || { echo "FAIL: PHASE_03 invariants of the source"; cat "$OUT/phase03_before.json"; }
cat "$OUT/phase03_before.json"

echo "== [1d] PHASE_04 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase04.py) > "$OUT/phase04_before.json" 2>"$WORK/verify04_before.err"   || { echo "FAIL: PHASE_04 invariants of the source"; cat "$OUT/phase04_before.json"; }
cat "$OUT/phase04_before.json"

echo "== [1e] PHASE_05 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase05.py) > "$OUT/phase05_before.json" 2>"$WORK/verify05_before.err"   || { echo "FAIL: PHASE_05 invariants of the source"; cat "$OUT/phase05_before.json"; }
cat "$OUT/phase05_before.json"

echo "== [1f] PHASE_06 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase06.py) > "$OUT/phase06_before.json" 2>"$WORK/verify06_before.err"   || { echo "FAIL: PHASE_06 invariants of the source"; cat "$OUT/phase06_before.json"; }
cat "$OUT/phase06_before.json"

echo "== [1g] PHASE_11 invariants before the dump"
(cd "$ROOT" && PGDATABASE="$SRC" "$PYTHON" ops/backup/drill_verify_phase11.py) > "$OUT/phase11_before.json" 2>"$WORK/verify11_before.err"   || { echo "FAIL: PHASE_11 invariants of the source"; cat "$OUT/phase11_before.json"; }
cat "$OUT/phase11_before.json"

echo "== [2] fingerprint before"
fingerprint "$SRC" > "$OUT/fingerprint_before.txt" || { echo "FAIL: fingerprint of $SRC" >&2; exit 1; }
cat "$OUT/fingerprint_before.txt"
TABLES="$(grep -c -v -E '^(triggers|functions) ' "$OUT/fingerprint_before.txt" | tr -d ' ')"
SRC_SIZE="$(admin -d postgres -c "SELECT pg_database_size('$SRC')")"
MIGRATIONS_BEFORE="$(admin -d "$SRC" -c "SELECT count(*) FROM django_migrations")"

echo "== [3] pg_dump -Fc"
T1="$(ms)"
"$PG_DUMP" -Fc -Z 6 -d "$SRC" -f "$DUMP" || { echo "FAIL: pg_dump" >&2; exit 1; }
T2="$(ms)"
SHA_DUMP="$(sha256sum "$DUMP" | cut -d' ' -f1)"
DUMP_BYTES="$(wc -c < "$DUMP" | tr -d ' ')"
echo "dump sha256=$SHA_DUMP bytes=$DUMP_BYTES"
"$PG_RESTORE" --list "$DUMP" > "$WORK/toc.txt" || { echo "FAIL: dump TOC unreadable" >&2; exit 1; }
TOC_ENTRIES="$(grep -c -v '^;' "$WORK/toc.txt" | tr -d ' ')"

p11() { (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_phase11.py "$@"); }
if "$PG_RESTORE" -f - "$DUMP" | p11 scan; then
  check "dump holds no text of the assistant, no data key and no key of a month, in any spelling (dynamic field values are readable: the backup itself must be encrypted)" PASS
else
  check "dump holds no text of the assistant and no key" FAIL
fi

echo "== [4] drop source database (simulated loss)"
admin -d postgres -c "DROP DATABASE $SRC WITH (FORCE)" >/dev/null || exit 1
gone="$(admin -d postgres -c "SELECT count(*) FROM pg_database WHERE datname = '$SRC'")"
if [ "$gone" = "0" ]; then check "source database dropped before restore" PASS; else check "source database dropped before restore" FAIL; fi

echo "== [5] verify dump checksum, restore into $DST"
SHA_AGAIN="$(sha256sum "$DUMP" | cut -d' ' -f1)"
if [ "$SHA_AGAIN" = "$SHA_DUMP" ]; then check "dump sha256 unchanged before restore" PASS; else check "dump sha256 unchanged before restore" FAIL; fi
T3="$(ms)"
admin -d postgres -c "CREATE DATABASE $DST ENCODING 'UTF8' TEMPLATE template0" >/dev/null || exit 1
if "$PG_RESTORE" --single-transaction --exit-on-error -d "$DST" "$DUMP"; then check "pg_restore --single-transaction --exit-on-error" PASS; else check "pg_restore --single-transaction --exit-on-error" FAIL; fi
T4="$(ms)"

echo "== [6] verify restored database"
if fingerprint "$DST" > "$OUT/fingerprint_after.txt"; then
  check "fingerprint of restored database readable" PASS
else
  check "fingerprint of restored database readable" FAIL
fi
# 11 = public tables after migrations 0001-0006 (django_migrations + 10 platform tables)
if [ "$TABLES" -ge 11 ]; then check "fingerprint covers all public tables ($TABLES)" PASS; else check "fingerprint covers all public tables" FAIL "only $TABLES"; fi
if diff -u "$OUT/fingerprint_before.txt" "$OUT/fingerprint_after.txt" > "$OUT/fingerprint_diff.txt"; then
  check "row counts + table checksums + triggers + functions identical" PASS "$TABLES tables"
else
  check "row counts + table checksums + triggers + functions identical" FAIL "see fingerprint_diff.txt"
fi
MIGRATIONS_AFTER="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations")"
if [ "$MIGRATIONS_AFTER" = "$MIGRATIONS_BEFORE" ] && manage "$DST" migrate --check --noinput >/dev/null 2>&1; then
  check "migrations state: $MIGRATIONS_AFTER applied, migrate --check clean" PASS
else
  check "migrations state: migrate --check clean" FAIL "before=$MIGRATIONS_BEFORE after=$MIGRATIONS_AFTER"
fi
err="$(admin -d "$DST" -c "DELETE FROM platform_audit_event" 2>&1 >/dev/null || true)"
if printf '%s' "$err" | grep -q "append-only"; then check "audit append-only trigger enforced after restore" PASS; else check "audit append-only trigger enforced after restore" FAIL; fi
labelled="$(admin -d "$DST" -c "SELECT count(*) FROM platform_outbox_event WHERE payload->>'label' = 'synthetic_drill'")"
if [ "$labelled" = "$ROWS" ]; then check "synthetic labelled outbox rows restored ($labelled)" PASS; else check "synthetic labelled outbox rows restored" FAIL "found $labelled"; fi
if manage "$DST" outbox_status --json > "$WORK/outbox.json" 2>/dev/null; then check "application reads restored DB (outbox_status)" PASS; else check "application reads restored DB (outbox_status)" FAIL; fi
# PHASE_01 / 01.7: the PHASE_01 tables, migrations 0011-0018 and the audit hash chain survive dump + restore
p01="$(admin -d "$DST" -c "SELECT (SELECT count(*) FROM platform_user WHERE username LIKE 'syn.drill.%') * (SELECT count(*) FROM platform_org_unit WHERE code LIKE 'syn_drill_%') * (SELECT count(*) FROM platform_role_assignment WHERE reason = 'synthetic_drill') * (SELECT count(*) FROM platform_work_task) * (SELECT count(*) FROM platform_approval_request) * (SELECT count(*) FROM platform_document_revision) * (SELECT count(*) FROM platform_job_run WHERE state = 'SUCCEEDED') * (SELECT count(*) FROM platform_outbox_event WHERE delivery_status = 'DISCARDED')")"
if [ -n "$p01" ] && [ "$p01" -gt 0 ]; then check "PHASE_01 rows restored (user, org unit, role assignment, task, approval, document revision, job runs, DISCARDED event)" PASS; else check "PHASE_01 rows restored" FAIL "product=$p01"; fi
m01="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^001[1-8]_'")"
if [ "$m01" = "8" ]; then check "migrations 0011-0018 recorded in the restored DB" PASS; else check "migrations 0011-0018 recorded in the restored DB" FAIL "found $m01"; fi
if manage "$DST" shell -c "import sys; from platform_core.engine import audit_chain as ac; r = ac.check_chain(); sys.exit(0 if r.first_broken is None and r.checked > 0 else 1)" >/dev/null 2>&1; then check "audit hash chain verifies after restore" PASS; else check "audit hash chain verifies after restore" FAIL; fi
if manage "$DST" job_status --json > "$WORK/jobs.json" 2>/dev/null; then check "application reads restored DB (job_status)" PASS; else check "application reads restored DB (job_status)" FAIL; fi
# PHASE_02 / 02.7: tables, counters and commit-time invariants survive dump + restore
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase02.py) > "$OUT/phase02_after.json" 2>"$WORK/verify_after.err"; then
  check "PHASE_02 invariants after restore (serials gapless from 63001, line/serial pairing, snapshots, versions, number counters, import batches)" PASS
else
  check "PHASE_02 invariants after restore" FAIL "see phase02_after.json"
fi
b_counts="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase02_before.json" 2>/dev/null)"
a_counts="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase02_after.json" 2>/dev/null)"
if [ -n "$b_counts" ] && [ "$b_counts" = "$a_counts" ]; then check "PHASE_02 row and counter counts identical before dump / after restore" PASS; else check "PHASE_02 counts identical" FAIL; fi
m02="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(19|2[0-8])_'")"
if [ "$m02" = "10" ]; then check "migrations 0019-0028 recorded in the restored DB" PASS; else check "migrations 0019-0028 recorded in the restored DB" FAIL "found $m02"; fi
if grep -q '"IMPORT_APPLY_FAILED"' "$WORK/jobs.json" 2>/dev/null; then check "failed Planning apply still reported by job_status after restore (IMPORT_APPLY_FAILED)" PASS; else check "failed Planning apply reported by job_status after restore" FAIL; fi
# PHASE_03 / 03.7: engineering / toolroom tables, the DXF attempt chain and the imports survive dump + restore
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase03.py) > "$OUT/phase03_after.json" 2>"$WORK/verify03_after.err"; then
  check "PHASE_03 invariants after restore (DXF runs published all-or-nothing, attempt chain, tracker register rows, active rule golden batch, cliche conflict variants)" PASS
else
  check "PHASE_03 invariants after restore" FAIL "see phase03_after.json"
fi
b03="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase03_before.json" 2>/dev/null)"
a03="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase03_after.json" 2>/dev/null)"
if [ -n "$b03" ] && [ "$b03" = "$a03" ]; then check "PHASE_03 row counts identical before dump / after restore" PASS; else check "PHASE_03 counts identical" FAIL; fi
m03="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(29|3[0-8])_'")"
if [ "$m03" = "10" ]; then check "migrations 0029-0038 recorded in the restored DB" PASS; else check "migrations 0029-0038 recorded in the restored DB" FAIL "found $m03"; fi
q03="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["dxf_extraction"]["queued"])' "$WORK/jobs.json" 2>/dev/null)"
if [ "$q03" = "1" ]; then check "re-queued DXF attempt still visible to job_status after restore (dxf_extraction.queued=1)" PASS; else check "re-queued DXF attempt visible to job_status after restore" FAIL "queued=$q03"; fi
# PHASE_04 / 04.7: material master, BOM / OPC revisions, time study evidence and the BOM dry run survive dump +
# restore
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase04.py) > "$OUT/phase04_after.json" 2>"$WORK/verify04_after.err"; then
  check "PHASE_04 invariants after restore (Rahkaran source read-only + applied, BOM tree and lines, OPC DAG, append-only observations, dry run only, matrix v4.0)" PASS
else
  check "PHASE_04 invariants after restore" FAIL "see phase04_after.json"
fi
b04="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase04_before.json" 2>/dev/null)"
a04="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase04_after.json" 2>/dev/null)"
if [ -n "$b04" ] && [ "$b04" = "$a04" ]; then check "PHASE_04 row counts identical before dump / after restore" PASS; else check "PHASE_04 counts identical" FAIL; fi
m04="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(39|4[0-5])_'")"
if [ "$m04" = "7" ]; then check "migrations 0039-0045 recorded in the restored DB" PASS; else check "migrations 0039-0045 recorded in the restored DB" FAIL "found $m04"; fi
d04="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["bom_dry_run"]["awaiting_decision"])' "$WORK/jobs.json" 2>/dev/null)"
if [ "$d04" = "1" ]; then check "column map awaiting engineering's decision still visible to job_status after restore (bom_dry_run.awaiting_decision=1)" PASS; else check "column map awaiting decision visible to job_status after restore" FAIL "awaiting_decision=$d04"; fi
# PHASE_05 / 05.7: roster, calendars, machines, programs, runs, the committed schedule and the 05.6 staging /
# repair-need queue survive dump + restore
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase05.py) > "$OUT/phase05_after.json" 2>"$WORK/verify05_after.err"; then
  check "PHASE_05 invariants after restore (one committed version from an approved run, zero resource overlap, WHAT_IF never committed, TENTATIVE only, maker != checker, minimal roster, signals / repair needs, matrix v5.0)" PASS
else
  check "PHASE_05 invariants after restore" FAIL "see phase05_after.json"
fi
b05="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase05_before.json" 2>/dev/null)"
a05="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase05_after.json" 2>/dev/null)"
if [ -n "$b05" ] && [ "$b05" = "$a05" ]; then check "PHASE_05 row counts identical before dump / after restore" PASS; else check "PHASE_05 counts identical" FAIL; fi
m05="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(4[6-9]|50)_'")"
if [ "$m05" = "5" ]; then check "migrations 0046-0050 recorded in the restored DB" PASS; else check "migrations 0046-0050 recorded in the restored DB" FAIL "found $m05"; fi
c05="$("$PYTHON" -c 'import json,sys; c=json.load(open(sys.argv[1]))["capacity_solve"]; print("%s/%s/%s" % (c["queued"], c["planning_inputs_lost"], int(c["open_repair_needs"] > 0)))' "$WORK/jobs.json" 2>/dev/null)"
if [ "$c05" = "0/0/1" ]; then check "capacity_solve health readable after restore (no queued run, no lost input, open repair needs visible)" PASS; else check "capacity_solve health after restore" FAIL "queued/lost/needs=$c05"; fi
# PHASE_06 / 06.7: locations, lots, the stock ledger and balances, holds, counts, the Rahkaran import (profile,
# batch, raw cells, staged snapshot, conflict) and the 06.6 input signals survive dump + restore
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase06.py) > "$OUT/phase06_after.json" 2>"$WORK/verify06_after.err"; then
  check "PHASE_06 invariants after restore (balances = ledger, no negative stock, Rahkaran read-only, one batch per file, sensitive column never stored, maker != checker, input signals, matrix v6.0)" PASS
else
  check "PHASE_06 invariants after restore" FAIL "see phase06_after.json"
fi
b06="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase06_before.json" 2>/dev/null)"
a06="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase06_after.json" 2>/dev/null)"
if [ -n "$b06" ] && [ "$b06" = "$a06" ]; then check "PHASE_06 row counts identical before dump / after restore" PASS; else check "PHASE_06 counts identical" FAIL; fi
m06="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^00(5[1-9]|6[0-3])_'")"
if [ "$m06" = "13" ]; then check "migrations 0051-0063 recorded in the restored DB" PASS; else check "migrations 0051-0063 recorded in the restored DB" FAIL "found $m06"; fi
c06="$("$PYTHON" -c 'import json,sys; c=json.load(open(sys.argv[1]))["warehouse_inputs"]; print("%s/%s/%s" % (c["lost_inputs"], c["import"]["failures_since_success"], int(c["consumer"] == "warehouse.material_inputs")))' "$WORK/jobs.json" 2>/dev/null)"
if [ "$c06" = "0/0/1" ]; then check "warehouse_inputs health readable after restore (no lost input, no import failure)" PASS; else check "warehouse_inputs health after restore" FAIL "lost/failures/consumer=$c06"; fi
# PHASE_11 / 11.7: rules, layouts, values and the trace of the assistant survive; the key is not in the backup
if (cd "$ROOT" && PGDATABASE="$DST" "$PYTHON" ops/backup/drill_verify_phase11.py) > "$OUT/phase11_after.json" 2>"$WORK/verify11_after.err"; then
  check "PHASE_11 invariants after restore (second person on every publication, one publication per scope, put back = new version, texts sealed, answer with source, spent within the ceiling, guards enabled)" PASS
else
  check "PHASE_11 invariants after restore" FAIL "see phase11_after.json"
fi
b11="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase11_before.json" 2>/dev/null)"
a11="$("$PYTHON" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["counts"], sort_keys=True))' "$OUT/phase11_after.json" 2>/dev/null)"
if [ -n "$b11" ] && [ "$b11" = "$a11" ]; then check "PHASE_11 row counts identical before dump / after restore" PASS; else check "PHASE_11 counts identical" FAIL; fi
m11="$(admin -d "$DST" -c "SELECT count(*) FROM django_migrations WHERE app = 'platform_core' AND name ~ '^110[1-4]_'")"
if [ "$m11" = "4" ]; then check "migrations 1101-1104 recorded in the restored DB" PASS; else check "migrations 1101-1104 recorded in the restored DB" FAIL "found $m11"; fi
OTHER="$WORK/other-keys"; COPY="$WORK/forgotten-copy"  # a wrong directory; a copy that nobody keeps in step
cp -a "$ALEEKHAN_AI_KEY_DIR" "$COPY" && cp -a "$COPY" "$OTHER" || exit 1
for k in "$OTHER"/*.key; do head -c 32 /dev/urandom > "$k"; done
verdict() { if [ "$2" -eq 0 ]; then check "$1" PASS; else check "$1" FAIL; fi; }  # name exit-code
(unset ALEEKHAN_AI_KEY_DIR; p11 read --closed); verdict "restored texts do not open without the key directory (the data key is there)" $?
(export ALEEKHAN_AI_KEY_DIR="$OTHER"; p11 read --closed); verdict "restored texts do not open with other keys of the same names" $?
p11 read; verdict "restored texts open with the key directory that was kept apart" $?
(export ALEEKHAN_DATA_KEYS="drill-1:$(drill_key)"; p11 read); verdict "restored texts do not depend on the data key of the server" $?
p11 mfa; verdict "restored secret of the second factor opens with the data key" $?
(unset ALEEKHAN_AI_KEY_DIR; p11 mfa); verdict "restored secret of the second factor does not depend on the key directory" $?
(unset ALEEKHAN_DATA_KEYS ALEEKHAN_DATA_KEY_CURRENT; p11 mfa --closed); verdict "restored secret of the second factor does not open without the data key" $?
(export ALEEKHAN_DATA_KEYS="drill-1:$(drill_key)"; p11 mfa --closed); verdict "restored secret of the second factor does not open with another key of the same name" $?
T5="$(ms)"
# after the measured recovery: a backup older than the retention period brings the texts back
if p11 purge; then check "91 days later the restored copy still holds the texts, and one run of run_ai_retention deletes them all" PASS; else check "texts older than the retention period deleted after a restore" FAIL; fi
p11 destroy; verdict "after the month and its 90 days run_ai_retention destroys the key: one record, the name is kept, a second pass does nothing" $?

echo "== [7] the same dump once more, after the destruction of the key"
[ "$(sha256sum "$DUMP" | cut -d' ' -f1)" = "$SHA_DUMP" ]; verdict "the dump is the same file (sha256)" $?
admin -d postgres -c "DROP DATABASE $DST WITH (FORCE)" >/dev/null && admin -d postgres -c "CREATE DATABASE $DST ENCODING 'UTF8' TEMPLATE template0" >/dev/null || exit 1
"$PG_RESTORE" --single-transaction --exit-on-error -d "$DST" "$DUMP"; verdict "pg_restore of the same dump after the destruction" $?
p11 read --gone; verdict "the same dump: no text of the assistant opens any more, every list names it, no key is made again" $?
p11 mfa; verdict "the same dump: the secret of the second factor still opens (the data keys are untouched)" $?
(export ALEEKHAN_AI_KEY_DIR="$COPY"; p11 read); verdict "the risk is real: a copy of the key directory that did not follow the destruction still opens them (BACKUP_RESTORE.md 12)" $?
p11 purge; verdict "the same dump: run_ai_retention deletes the closed texts too" $?
p11 destroy; verdict "the same dump: the destruction is recorded in the restored audit as well" $?

[ "$FAILS" -eq 0 ] && STATUS="PASS"
DUMP_MS=$((T2 - T1)); RESTORE_MS=$((T4 - T3)); VERIFY_MS=$((T5 - T4)); TOTAL_MS=$((T5 - T0))
RECOVERY_MS=$((T5 - T3))
FINISHED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
COMMIT="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
DIRTY="$(git -C "$ROOT" status --porcelain --untracked-files=no 2>/dev/null | wc -l | tr -d ' ')"

{
  printf '{\n'
  printf '  "drill": "backup-restore",\n  "status": "%s",\n  "started_at": "%s",\n  "finished_at": "%s",\n' "$STATUS" "$STARTED" "$FINISHED"
  printf '  "machine": "%s",\n  "commit": "%s",\n  "worktree_modified_files": %s,\n' "${ALEEKHAN_MACHINE:-unnamed}" "$COMMIT" "$DIRTY"
  printf '  "server_version": "%s",\n  "pg_dump": "%s",\n  "synthetic_rows": %s,\n' "$SERVER" "$DUMP_VERSION" "$ROWS"
  printf '  "source_db_bytes": %s,\n  "dump_format": "custom (-Fc -Z 6)",\n  "dump_bytes": %s,\n  "dump_toc_entries": %s,\n' "$SRC_SIZE" "$DUMP_BYTES" "$TOC_ENTRIES"
  printf '  "dump_sha256": "%s",\n  "dump_sha256_verified_before_restore": %s,\n' "$SHA_DUMP" "$([ "$SHA_AGAIN" = "$SHA_DUMP" ] && echo true || echo false)"
  printf '  "timings_ms": {"dump": %s, "restore": %s, "verify": %s, "recovery_restore_plus_verify": %s, "total": %s},\n' "$DUMP_MS" "$RESTORE_MS" "$VERIFY_MS" "$RECOVERY_MS" "$TOTAL_MS"
  printf '  "targets": {"rpo": "1h (DEC-004)", "rto": "4h (DEC-004)", "note": "tiny synthetic dataset; RTO for production size must be re-measured on staging; RPO needs scheduled backups/WAL archiving (docs/ops/BACKUP_RESTORE.md)"},\n'
  printf '  "checks": [\n'
  for i in "${!CHECKS[@]}"; do sep=","; [ "$i" -eq $((${#CHECKS[@]} - 1)) ] && sep=""; printf '    %s%s\n' "${CHECKS[$i]}" "$sep"; done
  printf '  ]\n}\n'
} > "$OUT/drill_report.json"

{
  echo "# Backup / restore drill - $STATUS"
  echo
  echo "Synthetic data only (label \`synthetic_drill\`). Generated by \`ops/backup/drill.sh\`; see docs/ops/BACKUP_RESTORE.md."
  echo
  echo "| Item | Value |"
  echo "|---|---|"
  echo "| Started / finished (UTC) | $STARTED / $FINISHED |"
  echo "| Machine / commit | ${ALEEKHAN_MACHINE:-unnamed} / \`$COMMIT\` (modified tracked files: $DIRTY) |"
  echo "| Server / pg_dump | $SERVER / $DUMP_VERSION |"
  echo "| Synthetic rows (audit+outbox pairs, staging rows) | $ROWS |"
  echo "| Source DB size | $SRC_SIZE bytes |"
  echo "| Dump (custom format, -Z 6) | $DUMP_BYTES bytes, $TOC_ENTRIES TOC entries |"
  echo "| Dump sha256 | \`$SHA_DUMP\` (re-verified before restore: $([ "$SHA_AGAIN" = "$SHA_DUMP" ] && echo yes || echo NO)) |"
  echo "| Dump / restore / verify | ${DUMP_MS} ms / ${RESTORE_MS} ms / ${VERIFY_MS} ms |"
  echo "| Recovery (restore + verify) / total drill | ${RECOVERY_MS} ms / ${TOTAL_MS} ms |"
  echo "| Targets (DEC-004) | RPO 1 h, RTO 4 h - this tiny synthetic run proves the procedure, not production-size timing |"
  echo
  echo "## Checks"
  echo
  for c in "${CHECKS[@]}"; do
    name="$(printf '%s' "$c" | sed -E 's/.*"check": "([^"]*)".*/\1/')"; res="$(printf '%s' "$c" | sed -E 's/.*"result": "([^"]*)".*/\1/')"
    echo "- $res - $name"
  done
  echo
  echo "Fingerprints: \`fingerprint_before.txt\`, \`fingerprint_after.txt\` (table rows md5), diff: \`fingerprint_diff.txt\`."
} > "$OUT/drill_report.md"

echo "== drill $STATUS: dump ${DUMP_MS} ms, restore ${RESTORE_MS} ms, verify ${VERIFY_MS} ms, total ${TOTAL_MS} ms, dump ${DUMP_BYTES} bytes sha256 $SHA_DUMP"
[ "$STATUS" = PASS ]
