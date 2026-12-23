# Used for 11_mutation.log. Needs PG* of a throw-away cluster, R = repository root, ALEEKHAN_TEST_DB_NAME=test_...
# mutation: change one guard of the TEST database, the tests must fail; then restore it from its definition
cd $R/backend; DB=$ALEEKHAN_TEST_DB_NAME; S=platform_core/tests/test_phase09_schema.py; C=platform_core/tests/test_phase09_db_races.py
bad=0; n=0
python -m pytest --create-db --reuse-db -q $S 2>&1 | tail -1
q(){ psql -d $DB -v ON_ERROR_STOP=1 "$@"; }
verdict(){ n=$((n+1)); case "$2" in FAILED*|ERROR*) echo "KILLED   $1: ${2##*::}";; *) echo "SURVIVED $1: $2"; bad=$((bad+1));; esac; }
run(){ python -m pytest --reuse-db -q -x "$@" 2>&1 | grep -E "^FAILED|^ERROR|passed" | head -1 | cut -c1-170; }
echo "-- every trigger of the five tables dropped, one at a time"
for t in $(q -Atc "select tgname from pg_trigger where not tgisinternal and tgrelid::regclass::text ~ '^(dispatch|fg)_' order by 1"); do
  def=$(q -Atc "select pg_get_triggerdef(oid) from pg_trigger where tgname='$t'"); tab=$(q -Atc "select tgrelid::regclass from pg_trigger where tgname='$t'")
  q -qc "drop trigger $t on $tab"; out=$(run $S); q -qc "$def"; verdict "$t" "$out"
done
echo "-- row locks removed, one place at a time (race tests)"
lock(){ # name, function, python expression on the source s
  def=$(q -Atc "select pg_get_functiondef('$2'::regproc)")
  mut=$(D="$def" python -c "import os; s=os.environ['D']; t=$3; assert t != s; print(t)") || { echo "BROKEN $1"; bad=$((bad+1)); return; }
  q -qc "$mut"; out=$(run $C); q -qc "$def"; verdict "$1" "$out"
}
L="' FOR NO KEY UPDATE'"
lock "shipment guard: order lines" phase09_shipment_guard "s.replace($L, '', 1)"
lock "shipment guard: documents" phase09_shipment_guard "s.replace($L, '#', 1).replace($L, '', 1).replace('#', $L)"
lock "shipment guard: order lines and document lines" phase09_shipment_guard "s.replace($L, '', 1).replace($L, '#', 1).replace($L, '').replace('#', $L)"
lock "shipment line guard: shipment" phase09_shipment_line_guard "s.replace($L + ';', ';', 1)"
lock "shipment line guard: order line" phase09_shipment_line_guard "s.replace(' FOR NO KEY UPDATE OF l', '')"
lock "document line guard: document" phase09_sales_document_line_guard "s.replace($L, '')"
echo "-- isolation level check removed (race tests)"
P="'PERFORM public.phase09_require_read_committed();'"
lock "shipment guard: read committed" phase09_shipment_guard "s.replace($P, '')"
lock "shipment line guard: read committed" phase09_shipment_line_guard "s.replace($P, '')"
lock "document guard: read committed" phase09_sales_document_guard "s.replace($P, '')"
lock "document line guard: read committed" phase09_sales_document_line_guard "s.replace($P, '')"
echo "mutations: $n, survived: $bad"
python -m pytest --reuse-db -q $S $C 2>&1 | tail -1
exit $bad
