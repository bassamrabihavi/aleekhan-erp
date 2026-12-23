# Used for 11_mutation.log. Needs PG* of a throw-away cluster, R = repository root, ALEEKHAN_TEST_DB_NAME=test_imp_p08.
# mutation: drop one guard trigger of the TEST database, the schema tests must fail; then restore from its definition
cd $R/backend; DB=$ALEEKHAN_TEST_DB_NAME; S=platform_core/tests/test_phase08_schema.py; bad=0
python -m pytest --create-db --reuse-db -q $S 2>&1 | tail -1
for t in $(psql -d $DB -Atc "select tgname from pg_trigger where not tgisinternal and tgrelid::regclass::text like 'quality\_%' and tgname !~ '_(touch|no_delete|append_only|a_terminal|b_immutable|c_lifecycle|d_frozen|e_draft_only|f_clean_file)$' order by 1"); do
  def=$(psql -d $DB -Atc "select pg_get_triggerdef(oid) from pg_trigger where tgname='$t'"); tab=$(psql -d $DB -Atc "select tgrelid::regclass from pg_trigger where tgname='$t'")
  psql -d $DB -qc "drop trigger $t on $tab"
  out=$(python -m pytest --reuse-db -q -x $S 2>&1 | grep -E "^FAILED|passed" | head -1 | cut -c1-150)
  psql -d $DB -qc "$def"
  case "$out" in FAILED*) echo "KILLED  $t: ${out##*::}";; *) echo "SURVIVED $t: $out"; bad=1;; esac
done
echo "-- race: FOR SHARE removed from the child guards"
for f in phase08_capa_guard phase08_permit_approval_guard; do
  def=$(psql -d $DB -Atc "select pg_get_functiondef('$f'::regproc)"); psql -d $DB -qc "${def//FOR SHARE/}"
  out=$(python -m pytest --reuse-db -q platform_core/tests/test_phase08_db_races.py 2>&1 | tail -1); psql -d $DB -qc "$def"
  case "$out" in *failed*) echo "KILLED  $f: $out";; *) echo "SURVIVED $f: $out"; bad=1;; esac
done
# the case row is locked twice for a defect: by the editor trigger, then by the guard; both locks are removed together
def=$(psql -d $DB -Atc "select pg_get_functiondef('phase08_ncr_defect_guard'::regproc)"); def2=$(psql -d $DB -Atc "select pg_get_functiondef('phase08_child_editor'::regproc)")
psql -d $DB -qc "${def//FOR SHARE/}"; psql -d $DB -qc "${def2//FOR NO KEY UPDATE/}"
out=$(python -m pytest --reuse-db -q platform_core/tests/test_phase08_db_races.py 2>&1 | tail -1); psql -d $DB -qc "$def"; psql -d $DB -qc "$def2"
case "$out" in *failed*) echo "KILLED  phase08_ncr_defect_guard + phase08_child_editor: $out";; *) echo "SURVIVED phase08_ncr_defect_guard + phase08_child_editor: $out"; bad=1;; esac
def=$(psql -d $DB -Atc "select pg_get_functiondef('phase08_spec_revision_guard'::regproc)"); psql -d $DB -qc "${def//FOR NO KEY UPDATE/}"
out=$(python -m pytest --reuse-db -q platform_core/tests/test_phase08_db_races.py 2>&1 | tail -1); psql -d $DB -qc "$def"
case "$out" in *failed*) echo "KILLED  phase08_spec_revision_guard (customer row lock removed): $out";; *) echo "SURVIVED phase08_spec_revision_guard lock: $out"; bad=1;; esac
python -m pytest --create-db -q $S platform_core/tests/test_phase08_db_races.py 2>&1 | tail -1
exit $bad
