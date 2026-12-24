# shellcheck shell=bash
# shellcheck disable=SC2154  # variables and functions of roles_check.sh, which sources this file
# PHASE_10 / 10.7: the scheduled jobs under the app role, and pay closed to the read-only role.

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
assert {r['result'] for r in got.values()} == {'SUCCEEDED'}, got
req.refresh_from_db(); cert.refresh_from_db()
assert (req.stage, cert.status, PayRecord.objects.count()) == ('EFFECTIVE', 'EXPIRED', 1)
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

echo "== readonly role: no pay (10.7)"
for t in hr_pay_record hr_pay_change_request hr_pay_change_decision hr_pay_access_log hr_labour_rate_run \
  hr_labour_rate_run_input hr_pay_record_period_v costing_rate_revision costing_estimate costing_estimate_line \
  costing_quote_revision; do
  expect_denied "ro: SELECT $t" "$RO" "SELECT count(*) FROM $t"
  expect_ok "app: SELECT $t" "$APP" "SELECT count(*) FROM $t"
done
# also a table or view of a later migration, and single columns
open10="$(admin -d "$DB" -c "SELECT string_agg(c.relname, ',') FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r','v','m','p') AND c.relname ~ '^hr_(pay|labour_rate)' AND has_any_column_privilege('$RO', c.oid, 'SELECT')")"
if [ -z "$open10" ]; then record "ro: no SELECT on any pay or labour rate relation" PASS; else record "ro: no SELECT on any pay or labour rate relation" FAIL "$open10"; fi
expect_ok "ro: SELECT the other HR tables" "$RO" "SELECT count(*) FROM hr_certificate"
p10_ro_status() { p10_manage "$RO" job_status --json | grep -q '"pending": null'; }
p10_check "ro: job_status works and shows the due records as unknown" p10_ro_status
