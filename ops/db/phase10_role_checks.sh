# shellcheck shell=bash
# shellcheck disable=SC2154  # variables and functions of roles_check.sh, which sources this file
# PHASE_10 / 10.7: append-only tables, the jobs and the engine under the app role, and pay closed to the read-only role.

p10_manage() {  # role, then the arguments of manage.py
  local role="$1"
  shift
  (cd "$ROOT/backend" && env -u DATABASE_URL PGDATABASE="$DB" PGOPTIONS="-c role=$role" ALEEKHAN_ENV=test \
    DJANGO_SETTINGS_MODULE=aleekhan.settings_test "$PYTHON" manage.py "$@")
}
p10_check() {  # name command...
  local name="$1"
  shift
  if "$@" >/dev/null 2>"$OUT/phase10_roles.err"; then record "$name" PASS; else
    record "$name" FAIL "$(grep -E '^[A-Za-z_.0-9]+(Error|Exception|Denied|Privilege)' "$OUT/phase10_roles.err" | tail -n1 | tr -d '"' | cut -c1-200)"
  fi
}

echo "== app role: PHASE_10 tables (10.7 grants)"
P10_NO_DELETE="costing_rate_card costing_rate_revision costing_material_price_revision costing_estimate costing_quote
  costing_quote_revision hr_skill_assessment hr_certificate hr_training_record hr_pay_change_request hr_pay_change_cancellation analytics_metric_revision"
P10_APPEND_ONLY="costing_estimate_line hr_pay_change_decision hr_pay_record hr_pay_access_log hr_labour_rate_run
  hr_labour_rate_run_input analytics_metric analytics_metric_snapshot analytics_metric_lineage"
for t in $P10_NO_DELETE $P10_APPEND_ONLY; do expect_denied "app: DELETE $t" "$APP" "DELETE FROM $t"; done
for t in $P10_APPEND_ONLY; do expect_denied "app: UPDATE $t (append-only)" "$APP" "UPDATE $t SET id = id"; done
expect_denied "app: TRUNCATE pay access log" "$APP" "TRUNCATE hr_pay_access_log"
expect_denied "app: DISABLE the triggers of the pay access log" "$APP" "ALTER TABLE hr_pay_access_log DISABLE TRIGGER USER"
expect_denied "app: replace the guard of a pay record" "$APP" "CREATE OR REPLACE FUNCTION phase10_pay_record_guard() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'"
expect_denied "app: DROP the ciphertext check of pay" "$APP" "ALTER TABLE hr_pay_record DROP COLUMN salary_value_encrypted"
# a table of a later migration too: every guarded table has the privilege revoked, and the lists above are complete
p10_guarded="FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE NOT g.tgisinternal AND c.relname ~ '^(costing|hr|analytics)_'"
gap10="$(admin -d "$DB" -c "SELECT string_agg(DISTINCT c.relname, ',') $p10_guarded AND ((g.tgname ~ '_(no_delete|append_only)\$' AND has_table_privilege('$APP', c.oid, 'DELETE')) OR (g.tgname ~ '_append_only\$' AND has_any_column_privilege('$APP', c.oid, 'UPDATE')))")"
if [ -z "$gap10" ]; then record "PHASE_10 guarded tables: DELETE (and UPDATE on append-only) revoked from the app role" PASS; else record "PHASE_10 guarded tables: privileges revoked" FAIL "$gap10"; fi
n10="$(admin -d "$DB" -c "SELECT count(DISTINCT c.relname) $p10_guarded AND g.tgname ~ '_(no_delete|append_only)\$'")"
all10="$(admin -d "$DB" -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename ~ '^(costing|hr|analytics)_'")"
want10=$(($(echo $P10_NO_DELETE | wc -w) + $(echo $P10_APPEND_ONLY | wc -w)))
if [ "$n10" = "$want10" ] && [ "$all10" = "$want10" ]; then record "PHASE_10 tables = guarded tables = the probed lists ($n10)" PASS; else record "PHASE_10 tables = guarded tables = the probed lists" FAIL "tables $all10, guarded $n10, probed $want10"; fi

echo "== app role: the engine of PHASE_10 (pay change, labour rate run, rates, estimate, offer, jobs)"
p10_seed() {
  (cd "$ROOT" && env -u DATABASE_URL PGDATABASE="$DB" PGOPTIONS="-c role=$APP" ALEEKHAN_ENV=test \
    "$PYTHON" ops/backup/phase10_seed.py full "$OUT/phase10_seed.json")
}
p10_check "app: phase10_seed.py full" p10_seed
rm -f "$OUT/phase10_seed.json"

echo "== app role: the scheduled jobs of PHASE_10 (10.6)"
p10_check "app: synthetic due pay change and certificate, then the three jobs" p10_manage "$APP" shell -c "
import datetime as dt
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.hr.models import Certificate, PayRecord
from platform_core.jobs import phase10
req = f.approved_pay_request(f5.member(), f.D0, '1')
cert = Certificate.objects.create(member=f5.member(), resource_class=f5.resource_class(), title='synthetic',
                                  issued_on=f.D0, valid_until=f.D0 + dt.timedelta(days=1))
assert [j.pending for j in phase10.health().values()] == [1, 1, 0]
got = phase10.run_due()
assert {r['result'] for r in got.values()} <= {'SUCCEEDED', 'NOTHING_DUE'}, got
req.refresh_from_db(); cert.refresh_from_db()
assert (req.stage, cert.status, PayRecord.objects.filter(source_request=req).count()) == ('EFFECTIVE', 'EXPIRED', 1)
"
p10_check "app: a failing record is noted and the run ends FAILED" p10_manage "$APP" shell -c "
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.hr import pay
from platform_core.jobs import phase10
f.approved_pay_request(f5.member(), f.D0, '1')
real = pay._apply_due
def broken(*a, **k): raise RuntimeError
pay._apply_due = broken
assert phase10.run_due()['pay_effect_sweep']['error_code'] == 'PAY_SWEEP_INCOMPLETE'
job = phase10.health()['pay_effect_sweep']
assert (job.pending, job.failing, job.waiting) == (1, 1, 1), job
"
p10_check "app: manage.py run_phase10_jobs" p10_manage "$APP" run_phase10_jobs
p10_check "app: manage.py run_phase10_jobs --status" p10_manage "$APP" run_phase10_jobs --status
p10_check "app: manage.py job_status --json (10.6)" p10_manage "$APP" job_status --json

echo "== app role: nobody gets a role that reads pay without a second approval (P10-D17)"
expect_refused "app: assign the HR officer role as ACTIVE" "$APP" "INSERT INTO platform_role_assignment (id, user_id, role_id, scope_kind, status, granted_via, granted_by_id, reason, revoke_reason) SELECT gen_random_uuid(), (SELECT id FROM platform_user ORDER BY id LIMIT 1), r.id, 'GLOBAL', 'ACTIVE', 'ADMIN', (SELECT id FROM platform_user ORDER BY id DESC LIMIT 1), 'synthetic', '' FROM platform_role r WHERE r.code = 'hr_officer'" ck_role_assignment_second_approval
expect_denied "app: replace the rule for the second approval" "$APP" "CREATE OR REPLACE FUNCTION phase10_role_needs_second_approval(p_role_id uuid) RETURNS boolean LANGUAGE sql AS 'SELECT false'"
expect_denied "app: DISABLE the guard of role assignments" "$APP" "ALTER TABLE platform_role_assignment DISABLE TRIGGER trg_role_assignment_guard"
expect_denied "app: DROP the guard of pay grants" "$APP" "DROP TRIGGER trg_role_permission_pay_read ON platform_role_permission"

echo "== app role: no pay change of an inactive person, past the engine (P10-D12)"
p10_check "app: request and approval are refused, a rejection is not" p10_manage "$APP" shell -c "
from django.db import IntegrityError, transaction
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
def refused(fn):
    try:
        with transaction.atomic(): fn()
    except IntegrityError as exc:
        return '_member_active' in str(exc)
m = f5.member()
req = f.pay_request(m)
f.submit_pay(req)
type(m).objects.filter(pk=m.pk).update(status='INACTIVE')
assert refused(lambda: f.pay_request(m)) and refused(lambda: f.pay_decision(req, 'PERFORMANCE_REVIEW'))
f.pay_decision(req, 'PERFORMANCE_REVIEW', decision='REJECT')
"
expect_denied "app: DISABLE the guard of inactive persons" "$APP" "ALTER TABLE hr_pay_change_decision DISABLE TRIGGER trg_hr_pay_change_decision_active"

echo "== app role: a deputy decides only for the person he stands in for (P10-D18, P10-D20); labels of estimates (DEC-011)"
expect_denied "app: replace the rule who holds a stage" "$APP" "CREATE OR REPLACE FUNCTION phase10_holders_of(p_action text) RETURNS SETOF uuid LANGUAGE sql AS 'SELECT id FROM platform_user'"
expect_denied "app: replace the rule which role is a deputy" "$APP" "CREATE OR REPLACE FUNCTION phase10_role_is_pay_deputy(p_role_id uuid) RETURNS boolean LANGUAGE sql AS 'SELECT false'"
expect_denied "app: DISABLE the guard of deputies" "$APP" "ALTER TABLE hr_pay_change_decision DISABLE TRIGGER trg_hr_pay_change_decision_deputy"
expect_denied "app: DISABLE the second approval of deputies" "$APP" "ALTER TABLE platform_approval_request DISABLE TRIGGER trg_approval_request_pay_deputy"
expect_denied "app: DISABLE the guard that a deputy holds no stage" "$APP" "ALTER TABLE platform_role_assignment DISABLE TRIGGER trg_role_assignment_pay_deputy"
expect_denied "app: replace the rule that a deputy holds no stage" "$APP" "CREATE OR REPLACE FUNCTION phase10_pay_deputy_clash(p_user_id uuid, p_role_id uuid, p_assignment_id uuid) RETURNS boolean LANGUAGE sql AS 'SELECT false'"
expect_ok "app: ask whether somebody would be both" "$APP" "SELECT phase10_pay_deputy_clash(gen_random_uuid(), gen_random_uuid(), NULL)"
expect_ok "app: ask who holds a stage" "$APP" "SELECT count(*) FROM phase10_holders_of('hr.payroll_performance.decide')"
expect_denied "app: DISABLE the label of estimated times" "$APP" "ALTER TABLE costing_estimate DISABLE TRIGGER trg_costing_estimate_time"

echo "== app role: an approved pay change is cancelled before its start date only, past the engine (P10-D11)"
p10_check "app: a cancellation moves the change, and no other way does" p10_manage "$APP" shell -c "
import datetime as dt
from django.db import IntegrityError, transaction
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import person
from platform_core.hr.models import PayChangeCancellation as C, PayChangeRequest as R
def refused(rule, fn):
    try:
        with transaction.atomic(): fn()
    except IntegrityError as exc:
        return rule in str(exc)
late = f.approved_pay_request(None, dt.date(2090, 1, 1))
past = f.approved_pay_request(None, f.D0)
ask = lambda r: C.objects.create(request=r, reason='x', requested_by=person(), created_by=person())
assert refused('_before_start', lambda: ask(past))
assert refused('_cancelled_by_row', lambda: R.objects.filter(pk=late.pk).update(stage='CANCELLED'))
row = C.objects.filter(pk=ask(late).pk)
row.update(status='APPROVED', decided_by=person(), decision_note='x')
late.refresh_from_db()
assert late.stage == 'CANCELLED'
assert refused('_approved_request', lambda: f.pay_record(late))
"
expect_denied "app: DISABLE the guard of cancellations" "$APP" "ALTER TABLE hr_pay_change_cancellation DISABLE TRIGGER trg_hr_pay_change_cancellation_guard"
expect_denied "app: DISABLE the way into CANCELLED" "$APP" "ALTER TABLE hr_pay_change_request DISABLE TRIGGER trg_hr_pay_change_request_cancelled"

echo "== readonly role: no pay (10.7)"
for t in hr_pay_record hr_pay_change_request hr_pay_change_decision hr_pay_change_cancellation hr_pay_access_log hr_labour_rate_run \
  hr_labour_rate_run_input hr_pay_record_period_v costing_rate_revision costing_estimate costing_estimate_line \
  costing_quote_revision platform_idempotency_record; do
  expect_denied "ro: SELECT $t" "$RO" "SELECT count(*) FROM $t"
  expect_ok "app: SELECT $t" "$APP" "SELECT count(*) FROM $t"
done
# also a table or view of a later migration, and single columns
open10="$(admin -d "$DB" -c "SELECT string_agg(c.relname, ',') FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r','v','m','p') AND c.relname ~ '^hr_(pay|labour_rate)' AND has_any_column_privilege('$RO', c.oid, 'SELECT')")"
if [ -z "$open10" ]; then record "ro: no SELECT on any pay or labour rate relation" PASS; else record "ro: no SELECT on any pay or labour rate relation" FAIL "$open10"; fi
# the labour rate that the seed computed from pay is in no table that is open to it; it must be found where it belongs
p10_with_rate() {  # condition on the tables c
  local q
  q="$(admin -d "$DB" -c "SELECT string_agg(format('SELECT %L WHERE EXISTS (SELECT 1 FROM %I x WHERE x::text LIKE %L)', c.relname, c.relname, '%' || r.amount || '%'), ' UNION ')
    FROM pg_class c, (SELECT trim_scale(amount_rial)::text AS amount FROM costing_rate_revision WHERE labour_rate_run_id IS NOT NULL) r
    WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' AND length(r.amount) >= 6 AND $1")" || return 1
  [ -n "$q" ] && admin -d "$DB" -c "$q"
}
home10="$(p10_with_rate "c.relname = 'costing_rate_revision'")"
seen10="$(p10_with_rate "has_table_privilege('$RO', c.oid, 'SELECT')")" || seen10="search failed"
if [ "$home10" = costing_rate_revision ] && [ -z "$seen10" ]; then record "ro: a labour rate from pay is in no table it may read" PASS; else record "ro: a labour rate from pay is in no table it may read" FAIL "$home10 / $seen10"; fi
expect_ok "ro: SELECT the other HR tables" "$RO" "SELECT count(*) FROM hr_certificate"
p10_ro_status() { p10_manage "$RO" job_status --json | grep -q '"pending": null'; }
p10_check "ro: job_status works and shows the due records as unknown" p10_ro_status

echo "== functions: nobody but the owner and the app role (REV-1344)"
p10_value() { if [ "$2" = "$3" ]; then record "$1" PASS; else record "$1" FAIL "$2, expected $3"; fi; }  # name got want
p10_functions() {  # condition on the functions p of the schema, without those of extensions -> number of functions
  admin -d "$DB" -c "SELECT count(*) FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace AND $1
    AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')"
}
p10_value "there are functions with owner rights to check" "$(p10_functions "p.prosecdef" | sed 's/^[1-9][0-9]*$/some/')" some
p10_value "PUBLIC may execute no function" "$(p10_functions "has_function_privilege('public', p.oid, 'EXECUTE')")" 0
p10_value "app: may execute no function with owner rights" "$(p10_functions "p.prosecdef AND has_function_privilege('$APP', p.oid, 'EXECUTE')")" 0
p10_value "app: may execute every other function" "$(p10_functions "NOT p.prosecdef AND NOT has_function_privilege('$APP', p.oid, 'EXECUTE')")" 0
expect_denied "ro: call a function" "$RO" "SELECT platform_param_int('synthetic')"

echo "== backup role: reads this database, writes nothing (REV-1341, REV-1342)"
p10_backup_role() { admin -d postgres -v db="$DB" -v owner="$OWNER" -v backup="$BACKUP" -f "$ROOT/ops/db/backup_role.sql"; }
p10_check "backup_role.sql" p10_backup_role
p10_check "backup_role.sql once more" p10_backup_role
# what a later migration would add, before anybody runs grants.sql
expect_ok "owner: a later table and function" "$OWNER" "CREATE TABLE p10_later (id integer); CREATE FUNCTION p10_later() RETURNS integer LANGUAGE sql AS 'SELECT 1'"
p10_value "later function: app may execute it, PUBLIC not" "$(admin -d "$DB" -c "SELECT has_function_privilege('$APP', 'p10_later()', 'EXECUTE') || ' ' || has_function_privilege('public', 'p10_later()', 'EXECUTE')")" "true false"
expect_ok "backup: SELECT a later table" "$BACKUP" "SELECT * FROM p10_later"
p10_dump() { PGOPTIONS="-c role=$BACKUP" "${PG_BIN:+$PG_BIN/}pg_dump" -Fc -d "$DB"; }
p10_check "backup: pg_dump of the whole database" p10_dump
p10_value "backup: no write privilege on any table, view or sequence" "$(admin -d "$DB" -c "SELECT count(*) FROM pg_class c
  WHERE c.relnamespace = 'public'::regnamespace AND CASE WHEN c.relkind = 'S' THEN has_sequence_privilege('$BACKUP', c.oid, 'USAGE, UPDATE')
    WHEN c.relkind IN ('r', 'v', 'm', 'p') THEN has_table_privilege('$BACKUP', c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
      OR has_any_column_privilege('$BACKUP', c.oid, 'INSERT, UPDATE, REFERENCES') ELSE false END")" 0
p10_value "backup: member of no role, transactions read-only by default" "$(admin -d "$DB" -c "SELECT (SELECT count(*) FROM pg_auth_members WHERE member = '$BACKUP'::regrole)
  || ' ' || (SELECT setconfig::text FROM pg_db_role_setting WHERE setrole = '$BACKUP'::regrole)")" "0 {default_transaction_read_only=on}"
expect_denied "backup: UPDATE pay" "$BACKUP" "UPDATE hr_pay_record SET id = id"
expect_denied "backup: DELETE the pay access log" "$BACKUP" "DELETE FROM hr_pay_access_log"
expect_denied "backup: INSERT audit" "$BACKUP" "$AUDIT_INSERT"
expect_denied "backup: CREATE TABLE" "$BACKUP" "CREATE TABLE p10_backup (id integer)"
expect_denied "backup: CREATE TEMP TABLE" "$BACKUP" "CREATE TEMP TABLE p10_backup (id integer)"
expect_denied "backup: create a large object" "$BACKUP" "SELECT lo_create(0)"
expect_denied "backup: create a large object with content" "$BACKUP" "SELECT lo_from_bytea(0, 'x')"
expect_denied "backup: password hashes of the roles" "$BACKUP" "SELECT count(*) FROM pg_authid"
expect_denied "backup: call a function" "$BACKUP" "SELECT platform_param_int('synthetic')"
expect_ok "owner: drop the later table and function" "$OWNER" "DROP TABLE p10_later; DROP FUNCTION p10_later()"
