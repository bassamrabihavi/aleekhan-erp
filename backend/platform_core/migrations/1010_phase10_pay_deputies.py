"""PHASE_10 / 10.3l: a named deputy decides a pay change about the production manager or the owner himself
(P10-D18 (b), the employer 2026-12-30). Matrix v10.3. TEMPORARY NUMBER, see 1001.

A deputy is a ROLE of its own and not a table of appointments: assigning a role already is audited, revocable, can
end by itself, waits for a second person (DEC-032: it holds ``hr.payroll_request.decide``, a business approval) and
has its page. Two roles, two permissions; **nobody is assigned** (DEC-003), the names are the employer's.

* ``hr.payroll_performance.deputise`` and ``hr.payroll_management.deputise``: the stage of that name, but only for a
  request about somebody who holds the permission of the stage himself. The HR stage has no deputy: not asked.
* ``phase10_holders_of(action)``: the one definition of "holds the stage", asked by the engine and the guard: a live
  assignment with GLOBAL scope to an ACTIVE role with the permission. The state of the user account does not
  count: a production manager whose account is locked stays the subject of his own request.
* ``trg_hr_pay_change_decision_deputy``: nobody decides about himself, and whoever has only the right of a deputy
  decides only about a holder of the stage. The other rights of a decider are checked by the engine, as before.
* ``trg_approval_request_pay_deputy``: DEC-055 (the owner approves the first holder of a role alone) does not apply
  to these two roles; otherwise the owner could name the approver of his own pay alone. Other roles are as before
  (P10-D19 is open).

Reverse: **refused** (``PHASE10_DEPUTY_ROLLBACK_REFUSED``) while an assignment to one of the two roles exists, also an ended one:
it says why somebody could decide. Decisions stay. Frozen data: no application code is imported.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "10.3"
DECISION = "DEC-022"  # who decides a pay change; P10-D18 is its follow-up and has no number of its own
PERFORMANCE = "hr.payroll_performance.deputise"
MANAGEMENT = "hr.payroll_management.deputise"
_FULL = (True, True, True)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    PERFORMANCE: ("تصمیم مرحله بررسی عملکرد به‌جای مدیر تولید، فقط درباره حقوق خود او", *_FULL),
    MANAGEMENT: ("تصمیم مرحله تأیید مدیریت به‌جای مالک، فقط درباره حقوق خود او", *_FULL),
}
ROLES: dict[str, str] = {
    "pay_deputy_production": "جانشین مدیر تولید در تغییر حقوق او",
    "pay_deputy_owner": "جانشین مالک در تغییر حقوق او",
}
GRANTS: dict[str, tuple[str, ...]] = {
    "hr.payroll_request.read": tuple(ROLES),
    "hr.payroll_request.decide": tuple(ROLES),
    PERFORMANCE: ("pay_deputy_production",),
    MANAGEMENT: ("pay_deputy_owner",),
}

FORWARD_SQL = """
CREATE FUNCTION phase10_holders_of(p_action text) RETURNS SETOF uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT DISTINCT a.user_id
      FROM public.platform_role_assignment a
      JOIN public.platform_role r ON r.id = a.role_id AND r.status = 'ACTIVE'
      JOIN public.platform_role_permission rp ON rp.role_id = r.id
     WHERE rp.permission_action = p_action AND rp.grant_mode = 'SCOPE'
       AND a.status = 'ACTIVE' AND a.scope_kind = 'GLOBAL' AND a.valid_from <= statement_timestamp()
       AND (a.valid_to IS NULL OR a.valid_to > statement_timestamp());
$fn$;
CREATE FUNCTION phase10_role_is_pay_deputy(p_role_id uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.platform_role_permission
                    WHERE role_id = p_role_id AND permission_action IN
                          ('hr.payroll_performance.deputise', 'hr.payroll_management.deputise'));
$fn$;

CREATE FUNCTION phase10_pay_decision_deputy() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    subject uuid;
    stage_right text := CASE NEW.stage WHEN 'PERFORMANCE_REVIEW' THEN 'hr.payroll_performance.decide'
                                       WHEN 'MANAGEMENT_APPROVAL' THEN 'hr.payroll_management.decide' END;
    deputy_right text := CASE NEW.stage WHEN 'PERFORMANCE_REVIEW' THEN 'hr.payroll_performance.deputise'
                                        WHEN 'MANAGEMENT_APPROVAL' THEN 'hr.payroll_management.deputise' END;
BEGIN
    SELECT m.user_id INTO subject FROM public.hr_pay_change_request q
      JOIN public.workforce_member m ON m.id = q.member_id WHERE q.id = NEW.request_id;
    IF subject = NEW.decided_by_id THEN
        RAISE EXCEPTION 'ck_hr_pay_change_decision_not_subject: OWN_RECORD, nobody decides about himself'
            USING ERRCODE = 'check_violation';
    END IF;
    IF deputy_right IS NOT NULL
       AND NEW.decided_by_id IN (SELECT public.phase10_holders_of(deputy_right))
       AND NEW.decided_by_id NOT IN (SELECT public.phase10_holders_of(stage_right))
       AND NOT EXISTS (SELECT 1 FROM public.phase10_holders_of(stage_right) h WHERE h = subject) THEN
        RAISE EXCEPTION 'ck_hr_pay_change_decision_deputy: a deputy decides only about the person he stands in for'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_hr_pay_change_decision_deputy BEFORE INSERT ON public.hr_pay_change_decision
    FOR EACH ROW EXECUTE FUNCTION phase10_pay_decision_deputy();

CREATE FUNCTION phase10_pay_deputy_bootstrap() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM public.platform_role_assignment a
                WHERE NEW.resource_type = 'role_assignment' AND a.id::text = NEW.resource_id
                  AND public.phase10_role_is_pay_deputy(a.role_id)) THEN
        RAISE EXCEPTION 'ck_approval_request_pay_deputy: a deputy for pay is approved by a second person, also the first one'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_approval_request_pay_deputy BEFORE INSERT OR UPDATE ON public.platform_approval_request
    FOR EACH ROW WHEN (NEW.bootstrap_self_approval) EXECUTE FUNCTION phase10_pay_deputy_bootstrap();
"""
REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_approval_request_pay_deputy ON public.platform_approval_request;
DROP FUNCTION IF EXISTS phase10_pay_deputy_bootstrap();
DROP TRIGGER IF EXISTS trg_hr_pay_change_decision_deputy ON public.hr_pay_change_decision;
DROP FUNCTION IF EXISTS phase10_pay_decision_deputy();
DROP FUNCTION IF EXISTS phase10_role_is_pay_deputy(uuid);
DROP FUNCTION IF EXISTS phase10_holders_of(text);
"""


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    permission, role, role_permission = (
        apps.get_model("platform_core", name) for name in ("Permission", "Role", "RolePermission")
    )
    for action, (desc, mfa, ba, sod) in PERMISSIONS.items():
        permission.objects.using(db).create(
            action=action,
            module="hr",
            description_fa=desc,
            sensitivity="",
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=DECISION,
        )
    roles = {
        code: role.objects.using(db).create(
            code=code,
            name_fa=name,
            kind="BUSINESS",
            status="DRAFT",
            decision_id=DECISION,
            provenance="MIGRATION_SEED",
        )
        for code, name in ROLES.items()
    }
    for action, codes in GRANTS.items():
        for code in codes:
            role_permission.objects.using(db).create(
                role=roles[code], permission_id=action, grant_mode="SCOPE", max_sensitivity=""
            )
    role.objects.using(db).filter(code__in=list(ROLES)).update(status="ACTIVE", matrix_version=MATRIX_VERSION)


def unseed(apps: Any, schema_editor: Any) -> None:
    run = schema_editor.execute
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT r.code FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE r.code = ANY(%s) ORDER BY r.code",
            [list(ROLES)],
        )
        assigned = [code for (code,) in cur.fetchall()]
    if assigned:
        raise RuntimeError(
            "PHASE10_DEPUTY_ROLLBACK_REFUSED: assignments exist to the role(s) " + ", ".join(assigned)
        )
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    run(
        "DELETE FROM platform_role_permission WHERE role_id IN (SELECT id FROM platform_role WHERE code = ANY(%s))",
        [list(ROLES)],
    )
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    run("DELETE FROM platform_role WHERE code = ANY(%s)", [list(ROLES)])
    run("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1009_phase10_inactive_member_pay"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),  # last here, so its refusal is first in the reverse
    ]
