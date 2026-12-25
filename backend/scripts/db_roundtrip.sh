#!/usr/bin/env bash
# Migration round-trip + schema-diff evidence (PHASE_00 / 00.2).
#
#   up (from empty DB) -> makemigrations --check -> schema dump A
#   -> migrate platform_core zero (rollback) -> schema dump Z (must contain only django_migrations)
#   -> up again -> schema dump B -> diff A B (must be empty)
#
# Connection comes from the environment (PGHOST/PGPORT/PGUSER/PGPASSWORD or a ~/.pgpass); the password is
# never printed. The script creates and finally drops a throw-away database ($ROUNDTRIP_DB).
#
# Usage: backend/scripts/db_roundtrip.sh <output-dir>
# Env:   PYTHON (default: python), PG_BIN (dir with psql/pg_dump, default: PATH),
#        ROUNDTRIP_DB (default: aleekhan_roundtrip), KEEP_DB=1 to keep the database afterwards.
set -euo pipefail

OUT="${1:?usage: db_roundtrip.sh <output-dir>}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python}"
PSQL="${PG_BIN:+$PG_BIN/}psql"
PG_DUMP="${PG_BIN:+$PG_BIN/}pg_dump"
DB="${ROUNDTRIP_DB:-aleekhan_roundtrip}"

case "$DB" in
  *[!a-z0-9_]*|"") echo "ROUNDTRIP_DB must match [a-z0-9_]+" >&2; exit 2 ;;
esac

export ALEEKHAN_ENV="${ALEEKHAN_ENV:-test}"
unset DATABASE_URL || true

dump_schema() {
  # pg_dump >= 17.6 writes a random "\restrict <key>" token; drop it so dumps are comparable.
  "$PG_DUMP" --schema-only --no-owner --no-privileges -d "$DB" | grep -v -E '^\\(un)?restrict ' > "$1"
}

tables() {
  "$PSQL" -d "$DB" -Atc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1"
}

manage() {
  (cd "$HERE" && PGDATABASE="$DB" "$PYTHON" manage.py "$@")
}

echo "== server: $("$PSQL" -d postgres -Atc 'SHOW server_version')"
echo "== drop/create throw-away database $DB"
"$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS $DB" >/dev/null
"$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB ENCODING 'UTF8' TEMPLATE template0" >/dev/null
echo "tables in empty DB: $(tables | wc -l | tr -d ' ')"

echo "== [1] migrate up from empty DB"
manage migrate --noinput
manage showmigrations platform_core
echo "== [2] makemigrations --check --dry-run (model/migration drift)"
manage makemigrations --check --dry-run
dump_schema "$OUT/schema_up_1.sql"
echo "tables after up #1:"; tables
echo "seed rows: $("$PSQL" -d "$DB" -Atc 'SELECT count(*) FROM platform_schema_meta')"

echo "== [3] migrate platform_core zero (full rollback)"
manage migrate platform_core zero --noinput
manage showmigrations platform_core
dump_schema "$OUT/schema_zero.sql"
echo "tables after rollback:"; tables
echo "platform functions left: $("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'platform\_%'")"
# PHASE_02 / 02.7 (REV-0223): the PHASE_02 trigger functions (identity_*, commercial_*, phase02_*) must be gone
# too; every application function family is counted and a leftover fails the round trip
# PHASE_03 / 03.2: engineering_*, supply_*, toolroom_* and phase03_* functions too
# PHASE_04 / 04.2: phase04_* and material_* functions too
# PHASE_05 / 05.2: phase05_* functions too
# PHASE_06 / 06.2: phase06_* functions too
# PHASE_07 / 07.2: phase07_*, PHASE_08 / 08.2: phase08_* functions, PHASE_09 / 09.2: phase09_* functions too
for fam in platform identity commercial phase02 engineering supply toolroom phase03 phase04 material phase05 phase06 phase07 phase08 phase09; do
  n="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc p JOIN pg_namespace s ON s.oid = p.pronamespace WHERE s.nspname = 'public' AND p.proname LIKE '${fam}\_%'" | tr -d '\r')"
  echo "${fam}_% functions left: $n"
  if [ "$n" != "0" ]; then echo "FAIL: ${fam}_% functions left after rollback: $n" >&2; exit 1; fi
done
remaining="$(tables | grep -v -x 'django_migrations' || true)"
if [ -n "$remaining" ]; then echo "FAIL: tables left after rollback: $remaining" >&2; exit 1; fi
# PHASE_01 / 01.2: migration 0008 installs btree_gist (exclusion constraints); its reverse must remove it
exts="$("$PSQL" -d "$DB" -Atc "SELECT string_agg(extname, ',' ORDER BY extname) FROM pg_extension WHERE extname <> 'plpgsql'")"
echo "extensions left (besides plpgsql): ${exts:-none}"
if [ -n "$exts" ]; then echo "FAIL: extensions left after rollback: $exts" >&2; exit 1; fi

echo "== [3b] partial rollback to the PHASE_00 schema (0006) and forward again"
manage migrate --noinput
manage migrate platform_core 0006 --noinput
echo "schema contract after partial rollback: $("$PSQL" -d "$DB" -Atc 'SELECT schema_contract FROM platform_schema_meta')"
# PHASE_04 / 04.3 rework (REV-0431): rollback to 0043 removes the 0044 release pins and restores the 0043 guard
manage migrate --noinput >/dev/null
manage migrate platform_core 0043 --noinput
pin_cols="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM information_schema.columns WHERE table_name = 'engineering_technical_package' AND column_name LIKE 'released\_%\_revision\_id'" | tr -d '\r\n')"
pin_guard="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname IN ('engineering_package_guard', 'phase04_production_sheet_guard') AND prosrc LIKE '%released_bom_revision_id%'" | tr -d '\r\n')"
echo "after rollback to 0043: release pin columns $pin_cols, guards naming the pins $pin_guard"
if [ "$pin_cols" != "0" ] || [ "$pin_guard" != "0" ]; then
  echo "FAIL: rollback to 0043 left 0044 objects" >&2; exit 1
fi
# PHASE_04 / 04.3: rollback to 0041 removes the matrix v4.0 (0042, DEC-074 (a) APPROVED) and the 0043 guards
manage migrate --noinput >/dev/null
manage migrate platform_core 0041 --noinput
p04_perms="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-074'" | tr -d '\r\n')"
p04_roles="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_role WHERE code IN ('time_study_observer', 'production_manager')" | tr -d '\r\n')"
owner_v4="$("$PSQL" -d "$DB" -Atc "SELECT matrix_version FROM platform_role WHERE code = 'owner_admin'" | tr -d '\r\n')"
rel_guard="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname = 'engineering_package_guard' AND prosrc LIKE '%release_bom_opc%'" | tr -d '\r\n')"
echo "after rollback to 0041: DEC-074 permissions $p04_perms, v4.0 roles $p04_roles, owner_admin matrix $owner_v4, 0043 release guard $rel_guard"
if [ "$p04_perms" != "0" ] || [ "$p04_roles" != "0" ] || [ "$owner_v4" != "3.0" ] || [ "$rel_guard" != "0" ]; then
  echo "FAIL: rollback to 0041 left PHASE_04 / 04.3 objects" >&2; exit 1
fi
# PHASE_09 / 09.2 (work-ahead): rollback to the PHASE_08 head leaves no dispatch table / phase09_* function
manage migrate --noinput >/dev/null
P09_BEFORE="$(sed -n 's/^ *("platform_core", "\([0-9]*_phase08[a-z0-9_]*\)"),$/\1/p' "$HERE"/platform_core/migrations/0900_*.py)"
if [ -z "$P09_BEFORE" ]; then echo "FAIL: no PHASE_08 dependency in 0900" >&2; exit 1; fi
manage migrate platform_core "$P09_BEFORE" --noinput
p09_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND (tablename LIKE 'dispatch\_%' OR tablename LIKE 'fg\_%')" | tr -d '\r\n')"
p09_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase09\_%'" | tr -d '\r\n')"
echo "after rollback to $P09_BEFORE: PHASE_09 tables $p09_tables, functions $p09_funcs"
if [ "$p09_tables" != "0" ] || [ "$p09_funcs" != "0" ]; then
  echo "FAIL: rollback to $P09_BEFORE left PHASE_09 objects" >&2; exit 1
fi
# PHASE_08 / 08.2 (work-ahead): rollback to the PHASE_07 head leaves no quality_* table / phase08_* function
manage migrate --noinput >/dev/null
# its name is read from the dependency of the first quality migration (the only place that names it)
P08_BEFORE="$(sed -n 's/^ *("platform_core", "\([0-9]*_phase07[a-z0-9_]*\)"),$/\1/p' "$HERE"/platform_core/migrations/0800_*.py)"
if [ -z "$P08_BEFORE" ]; then echo "FAIL: no PHASE_07 dependency in 0800" >&2; exit 1; fi
manage migrate platform_core "$P08_BEFORE" --noinput
p08_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'quality\_%'" | tr -d '\r\n')"
p08_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase08\_%'" | tr -d '\r\n')"
echo "after rollback to $P08_BEFORE: PHASE_08 tables $p08_tables, functions $p08_funcs"
if [ "$p08_tables" != "0" ] || [ "$p08_funcs" != "0" ]; then
  echo "FAIL: rollback to $P08_BEFORE left PHASE_08 objects" >&2; exit 1
fi
# PHASE_07 / 07.2: rollback to the PHASE_06 head (0061) leaves no PHASE_07 table / function / permission
manage migrate --noinput >/dev/null
manage migrate platform_core 0061 --noinput
p07_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND (tablename LIKE 'production\_%' OR tablename IN ('maintenance_order', 'maintenance_spare_part_need', 'maintenance_instrument', 'maintenance_calibration_record', 'maintenance_calibration_certificate', 'maintenance_posting'))" | tr -d '\r\n')"
p07_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase07\_%'" | tr -d '\r\n')"
p07_perms="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-112'" | tr -d '\r\n')"
echo "after rollback to 0061: PHASE_07 tables $p07_tables, functions $p07_funcs, DEC-112 permissions $p07_perms"
if [ "$p07_tables" != "0" ] || [ "$p07_funcs" != "0" ] || [ "$p07_perms" != "0" ]; then
  echo "FAIL: rollback to 0061 left PHASE_07 objects" >&2; exit 1
fi
# PHASE_06 / 06.2: rollback to the PHASE_05 head (0050) leaves no PHASE_06 table / view / function
manage migrate --noinput >/dev/null
manage migrate platform_core 0050 --noinput
p06_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND (tablename LIKE 'warehouse\_%' OR tablename IN ('integration_import_profile', 'integration_import_profile_revision', 'integration_source_cell', 'integration_reconciliation', 'integration_reconciliation_finding', 'supply_supplier', 'supply_purchase_requisition', 'supply_order', 'supply_order_line', 'supply_eta_revision', 'supply_requirement_run', 'supply_requirement_row'))" | tr -d '\r\n')"
p06_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase06\\_%'" | tr -d '\r\n')"
p06_view="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_views WHERE viewname = 'supply_order_line_received_v'" | tr -d '\r\n')"
echo "after rollback to 0050: PHASE_06 tables $p06_tables, functions $p06_funcs, view $p06_view"
if [ "$p06_tables" != "0" ] || [ "$p06_funcs" != "0" ] || [ "$p06_view" != "0" ]; then
  echo "FAIL: rollback to 0050 left PHASE_06 objects" >&2; exit 1
fi
# PHASE_05 / 05.2: rollback to the PHASE_04 head (0045) leaves no PHASE_05 table / view / function / job type /
# v5.0 permission or role, and owner_admin is back on matrix 4.0
manage migrate --noinput >/dev/null
manage migrate platform_core 0045 --noinput
p05_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename ~ '^(planning|resource|workforce|maintenance)_'" | tr -d '\r\n')"
p05_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc WHERE proname LIKE 'phase05\\_%'" | tr -d '\r\n')"
p05_view="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_views WHERE viewname = 'planning_demand_v'" | tr -d '\r\n')"
p05_perms="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-084'" | tr -d '\r\n')"
p05_roles="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_role WHERE code IN ('planning_manager', 'maintenance_officer', 'line_supervisor')" | tr -d '\r\n')"
p05_job="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_job_definition WHERE job_type = 'capacity_solve'" | tr -d '\r\n')"
owner_v5="$("$PSQL" -d "$DB" -Atc "SELECT matrix_version FROM platform_role WHERE code = 'owner_admin'" | tr -d '\r\n')"
echo "after rollback to 0045: PHASE_05 tables $p05_tables, functions $p05_funcs, view $p05_view, DEC-084 permissions $p05_perms, v5.0 roles $p05_roles, solver job type $p05_job, owner_admin matrix $owner_v5"
if [ "$p05_tables" != "0" ] || [ "$p05_funcs" != "0" ] || [ "$p05_view" != "0" ] || [ "$p05_perms" != "0" ] \
  || [ "$p05_roles" != "0" ] || [ "$p05_job" != "0" ] || [ "$owner_v5" != "4.0" ]; then
  echo "FAIL: rollback to 0045 left PHASE_05 objects" >&2; exit 1
fi
# PHASE_03 / 03.2: rollback to the last PHASE_02 migration (0029) leaves no PHASE_03 table / function / role
manage migrate --noinput >/dev/null
manage migrate platform_core 0029 --noinput
p03_tables="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND (tablename LIKE 'engineering\_%' OR tablename LIKE 'supply\_%' OR tablename LIKE 'toolroom\_%' OR tablename = 'commercial_cliche_artwork_approval')" | tr -d '
')"
p03_funcs="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM pg_proc p JOIN pg_namespace s ON s.oid = p.pronamespace WHERE s.nspname = 'public' AND (p.proname LIKE 'engineering\_%' OR p.proname LIKE 'supply\_%' OR p.proname LIKE 'toolroom\_%' OR p.proname LIKE 'phase03\_%' OR p.proname = 'commercial_artwork_guard')" | tr -d '
')"
p03_perms="$("$PSQL" -d "$DB" -Atc "SELECT count(*) FROM platform_permission WHERE decision_id = 'DEC-062'" | tr -d '
')"
owner_v="$("$PSQL" -d "$DB" -Atc "SELECT matrix_version FROM platform_role WHERE code = 'owner_admin'" | tr -d '
')"
echo "after rollback to 0029: PHASE_03 tables $p03_tables, functions $p03_funcs, DEC-062 permissions $p03_perms, owner_admin matrix $owner_v"
if [ "$p03_tables" != "0" ] || [ "$p03_funcs" != "0" ] || [ "$p03_perms" != "0" ] || [ "$owner_v" != "2.2" ]; then
  echo "FAIL: rollback to 0029 left PHASE_03 objects" >&2; exit 1
fi
manage migrate platform_core zero --noinput >/dev/null

echo "== [4] migrate up again"
manage migrate --noinput
dump_schema "$OUT/schema_up_2.sql"

echo "== [5] schema diff (up #1 vs up #2)"
if diff -u "$OUT/schema_up_1.sql" "$OUT/schema_up_2.sql" > "$OUT/schema_diff.txt"; then
  echo "schema diff: EMPTY ($(wc -l < "$OUT/schema_up_1.sql" | tr -d ' ') lines compared)"
else
  echo "FAIL: schema differs after round-trip, see schema_diff.txt" >&2; exit 1
fi

if [ "${KEEP_DB:-0}" != "1" ]; then
  "$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS $DB" >/dev/null
  echo "== dropped $DB"
fi
echo "ROUNDTRIP OK"
