# Used for 08_migrate_roundtrip.log. Needs PG* of a throw-away cluster, R = repository root, writable /tmp/p09.
# fresh DB p09_rt: migrate head -> dump A; -> 0059 -> dump P, compare with a fresh 0059; -> head -> dump B; diff
set -u; export ALEEKHAN_ENV=test
cd $R/backend
d(){ pg_dump --schema-only --no-owner -d $1 | grep -v '^\\\(un\)\?restrict' > /tmp/p09/$2.sql; }
export PGDATABASE=postgres
for x in p09_rt p09_rt_base; do psql -qc "DROP DATABASE IF EXISTS $x"; psql -qc "CREATE DATABASE $x"; done
m(){ PGDATABASE=$1 python manage.py migrate platform_core ${2:-} --noinput; }
B=0059_phase06_profile_revision_decision_guard
m p09_rt | tail -4; d p09_rt A
m p09_rt $B; d p09_rt P
echo "dispatch tables at $B: $(psql -d p09_rt -Atc "select count(*) from pg_tables where tablename ~ '^(dispatch|fg)_'")  phase09 functions: $(psql -d p09_rt -Atc "select count(*) from pg_proc where proname like 'phase09\_%'")"
m p09_rt_base $B | tail -1; d p09_rt_base Q
m p09_rt; d p09_rt B2
diff /tmp/p09/P.sql /tmp/p09/Q.sql > /tmp/p09/d1; echo "reversed schema vs fresh $B: diff $(wc -l < /tmp/p09/d1) lines"
diff /tmp/p09/A.sql /tmp/p09/B2.sql > /tmp/p09/d2; echo "head vs head after round trip: diff $(wc -l < /tmp/p09/d2) lines of $(wc -l < /tmp/p09/A.sql); sha256 $(sha256sum < /tmp/p09/A.sql | cut -c1-16) $(sha256sum < /tmp/p09/B2.sql | cut -c1-16)"
for x in p09_rt p09_rt_base; do psql -qc "DROP DATABASE $x"; done
[ ! -s /tmp/p09/d1 ] && [ ! -s /tmp/p09/d2 ]
