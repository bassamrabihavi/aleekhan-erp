# Used for logs/integration/08_migrate_roundtrip.log. Needs PG* of a throw-away cluster, R = repository root, writable /tmp/p08.
# For each target B: fresh DB at head -> dump; reverse to B -> compare schema and matrix rows with a fresh B; forward -> compare with the first dump.
set -u; export ALEEKHAN_ENV=test; bad=0
cd $R/backend
d(){ pg_dump --schema-only --no-owner -d $1 | grep -v '^\\\(un\)\?restrict' > /tmp/p08/$2.sql; }
m(){ PGDATABASE=$1 python manage.py migrate platform_core ${2:-} --noinput; }
cat > /tmp/p08/rows.sql <<'Q'
SELECT 'R', code, kind, status, matrix_version, decision_id FROM platform_role UNION ALL
SELECT 'P', action, mfa_step_up::text, business_approval::text, matrix_version, decision_id FROM platform_permission UNION ALL
SELECT 'G', r.code, g.permission_action, g.grant_mode, g.max_sensitivity, '' FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id
ORDER BY 1, 2, 3, 4, 5
Q
c(){ psql -d $1 -At -f /tmp/p08/rows.sql > /tmp/p08/$2.rows; }
cmp2(){ n=$(diff /tmp/p08/$1 /tmp/p08/$2 | wc -l); echo "$3: diff $n lines of $(wc -l < /tmp/p08/$2)"; [ "$n" = 0 ] || bad=1; }
for B in 0703_phase07_matrix_v70 0057_phase06_count_entry_mark; do
 export PGDATABASE=postgres
 for x in test_imp_rt test_imp_rt_base; do psql -qc "DROP DATABASE IF EXISTS $x"; psql -qc "CREATE DATABASE $x"; done
 echo "== target $B"
 m test_imp_rt | tail -4; d test_imp_rt A; c test_imp_rt A
 m test_imp_rt $B | tail -1; d test_imp_rt P; c test_imp_rt P
 echo "quality tables: $(psql -d test_imp_rt -Atc "select count(*) from pg_tables where tablename like 'quality\_%'"), phase08 functions: $(psql -d test_imp_rt -Atc "select count(*) from pg_proc where proname like 'phase08\_%'")"
 m test_imp_rt_base $B | tail -1; d test_imp_rt_base Q; c test_imp_rt_base Q
 m test_imp_rt | tail -1; d test_imp_rt B2; c test_imp_rt B2
 cmp2 P.sql Q.sql "schema reversed vs fresh $B"; cmp2 P.rows Q.rows "roles, permissions, grants reversed vs fresh $B"
 cmp2 A.sql B2.sql "schema at head before vs after"; cmp2 A.rows B2.rows "roles, permissions, grants at head before vs after"
done
for x in test_imp_rt test_imp_rt_base; do psql -qc "DROP DATABASE $x"; done
exit $bad
