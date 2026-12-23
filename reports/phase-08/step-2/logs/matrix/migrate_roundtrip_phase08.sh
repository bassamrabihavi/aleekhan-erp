# Used for logs/matrix/07_migrate_roundtrip.log. Needs PG* of a throw-away cluster, R = repository root, writable /tmp/p08.
# fresh DB test_imp_rt: migrate head -> dump A; -> 0057_phase06 -> dump P, compare with a fresh 0057_phase06; -> head -> dump B; diff
set -u; export ALEEKHAN_ENV=test
cd $R/backend
d(){ pg_dump --schema-only --no-owner -d $1 | grep -v '^\\\(un\)\?restrict' > /tmp/p08/$2.sql; }
export PGDATABASE=postgres
for x in test_imp_rt test_imp_rt_base; do psql -qc "DROP DATABASE IF EXISTS $x"; psql -qc "CREATE DATABASE $x"; done
m(){ PGDATABASE=$1 python manage.py migrate platform_core ${2:-} --noinput; }
B=0057_phase06_count_entry_mark
m test_imp_rt | tail -4; d test_imp_rt A
m test_imp_rt $B; d test_imp_rt P
echo "quality tables at $B: $(psql -d test_imp_rt -Atc "select count(*) from pg_tables where tablename like 'quality\_%'")  phase08 functions: $(psql -d test_imp_rt -Atc "select count(*) from pg_proc where proname like 'phase08\_%'")"
cat > /tmp/p08/rows.sql <<'Q'
SELECT 'R', code, kind, status, matrix_version, decision_id FROM platform_role UNION ALL
SELECT 'P', action, mfa_step_up::text, business_approval::text, matrix_version, decision_id FROM platform_permission UNION ALL
SELECT 'G', r.code, g.permission_action, g.grant_mode, g.max_sensitivity, '' FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id
ORDER BY 1, 2, 3
Q
c(){ psql -d $1 -At -f /tmp/p08/rows.sql > /tmp/p08/$2.rows; }
c test_imp_rt P
m test_imp_rt_base $B | tail -1; d test_imp_rt_base Q
c test_imp_rt_base Q
m test_imp_rt; d test_imp_rt B2
diff /tmp/p08/P.sql /tmp/p08/Q.sql > /tmp/p08/d1; echo "reversed schema vs fresh $B: diff $(wc -l < /tmp/p08/d1) lines"
diff /tmp/p08/A.sql /tmp/p08/B2.sql > /tmp/p08/d2; echo "head vs head after round trip: diff $(wc -l < /tmp/p08/d2) lines of $(wc -l < /tmp/p08/A.sql); sha256 $(sha256sum < /tmp/p08/A.sql | cut -c1-16) $(sha256sum < /tmp/p08/B2.sql | cut -c1-16)"
diff /tmp/p08/P.rows /tmp/p08/Q.rows > /tmp/p08/d3; echo "roles, permissions, grants reversed vs fresh $B: diff $(wc -l < /tmp/p08/d3) lines of $(wc -l < /tmp/p08/Q.rows)"
for x in test_imp_rt test_imp_rt_base; do psql -qc "DROP DATABASE $x"; done
[ ! -s /tmp/p08/d1 ] && [ ! -s /tmp/p08/d2 ] && [ ! -s /tmp/p08/d3 ]
