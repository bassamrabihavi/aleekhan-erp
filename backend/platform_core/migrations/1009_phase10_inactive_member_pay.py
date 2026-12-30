"""PHASE_10 / 10.3k: no pay change of an inactive person (P10-D12 (b), the employer 2026-12-30). TEMPORARY
NUMBER, see 1001.

``hr.pay`` refuses first; this is the same rule for every other way into the tables. While the roster entry
(``workforce_member.status``) is not ACTIVE the database refuses

* a new pay change request,
* DRAFT -> PERFORMANCE_REVIEW,
* a decision row APPROVE at any stage.

REJECT, WITHDRAWN and the pay record of a change approved before stay possible: nothing hangs and an approval is
not undone. The member row is locked as in ``phase10_pay_record_guard`` (no write), so a deactivation at the same
time waits or is seen. The decision trigger sorts before ``trg_hr_pay_change_decision_guard``: member first, then
request, the order of the pay record.

Forward: refuses nothing and changes no row; a waiting request of an inactive person can only be rejected from now
on. Reverse: the rule is gone, no data is lost. Frozen: no application code is imported.
"""

from django.db import migrations

FORWARD_SQL = """
CREATE FUNCTION phase10_pay_member_active() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    m uuid;
    s text;
BEGIN
    IF TG_TABLE_NAME = 'hr_pay_change_decision' THEN
        SELECT member_id INTO m FROM public.hr_pay_change_request WHERE id = NEW.request_id;
    ELSE
        m := NEW.member_id;
    END IF;
    SELECT status INTO s FROM public.workforce_member WHERE id = m FOR NO KEY UPDATE;
    -- a row that does not exist is the business of the foreign key
    IF s <> 'ACTIVE' THEN
        RAISE EXCEPTION 'ck_%_member_active: PAY_MEMBER_INACTIVE, no pay change of a person who is not active', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_request_active_insert BEFORE INSERT ON public.hr_pay_change_request
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_member_active();
CREATE TRIGGER trg_hr_pay_change_request_active_submit BEFORE UPDATE ON public.hr_pay_change_request
    FOR EACH ROW WHEN (OLD.stage = 'DRAFT' AND NEW.stage = 'PERFORMANCE_REVIEW')
    EXECUTE FUNCTION phase10_pay_member_active();
CREATE TRIGGER trg_hr_pay_change_decision_active BEFORE INSERT ON public.hr_pay_change_decision
    FOR EACH ROW WHEN (NEW.decision = 'APPROVE') EXECUTE FUNCTION phase10_pay_member_active();
"""
REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_hr_pay_change_decision_active ON public.hr_pay_change_decision;
DROP TRIGGER IF EXISTS trg_hr_pay_change_request_active_submit ON public.hr_pay_change_request;
DROP TRIGGER IF EXISTS trg_hr_pay_change_request_active_insert ON public.hr_pay_change_request;
DROP FUNCTION IF EXISTS phase10_pay_member_active();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1008_phase10_pay_role_approval"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
