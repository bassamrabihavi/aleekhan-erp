"""PHASE_10 / 10.3n: a named deputy decides the HR stage of a pay change about the HR manager himself (P10-D20 (a), the
employer 2027-01-02). Matrix v10.4. TEMPORARY NUMBER, see 1001.

The same mechanism as 1010 and its functions: role ``pay_deputy_hr`` with ``hr.payroll_hr.deputise``. It is named by a
second person too, also the first time; **nobody is assigned** (DEC-003). Two functions of 1010 learn the third right:
``phase10_role_is_pay_deputy`` and ``phase10_pay_decision_deputy``. The guard of cancellations (1012) stays as it is:
a cancellation is decided at the management stage only.

Reverse, **refused** (``PHASE10_DEPUTY_ROLLBACK_REFUSED``), before this migration changes anything:

* while an assignment to ``pay_deputy_hr`` exists, also an ended one;
* while any role outside the matrix, also a draft, holds one of the THREE rights of a deputy (REV-1526). The reverse of
  1010 would stop at such a role with a bare foreign key error after 1012 and 1011 are gone. 1010 is committed and stays
  as it is; asked here, the question comes before the first step of any longer way back.

Frozen data: no application code is imported, only the text of the two functions of 1010, for the reverse.
"""

from importlib import import_module
from typing import Any

from django.db import migrations

M1010 = import_module("platform_core.migrations.1010_phase10_pay_deputies")
MATRIX_VERSION = "10.4"
DECISION = "DEC-022"  # as 1010; P10-D20 is a follow-up without a number of its own
HR = "hr.payroll_hr.deputise"
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    HR: ("تصمیم مرحله بررسی منابع انسانی به‌جای مدیر منابع انسانی، فقط درباره حقوق خود او", True, True, True),
}
ROLES: dict[str, str] = {"pay_deputy_hr": "جانشین مدیر منابع انسانی در تغییر حقوق او"}
GRANTS: dict[str, tuple[str, ...]] = {
    "hr.payroll_request.read": tuple(ROLES),
    "hr.payroll_request.decide": tuple(ROLES),
    HR: tuple(ROLES),
}

FORWARD_SQL = """
CREATE OR REPLACE FUNCTION phase10_role_is_pay_deputy(p_role_id uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.platform_role_permission
                    WHERE role_id = p_role_id AND permission_action IN
                          ('hr.payroll_performance.deputise', 'hr.payroll_hr.deputise',
                           'hr.payroll_management.deputise'));
$fn$;
CREATE OR REPLACE FUNCTION phase10_pay_decision_deputy() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    subject uuid;
    stage_right text := CASE NEW.stage WHEN 'PERFORMANCE_REVIEW' THEN 'hr.payroll_performance.decide'
                                       WHEN 'HR_REVIEW' THEN 'hr.payroll_hr.decide'
                                       WHEN 'MANAGEMENT_APPROVAL' THEN 'hr.payroll_management.decide' END;
    deputy_right text := CASE NEW.stage WHEN 'PERFORMANCE_REVIEW' THEN 'hr.payroll_performance.deputise'
                                        WHEN 'HR_REVIEW' THEN 'hr.payroll_hr.deputise'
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
"""


def _of_1010(name: str) -> str:
    """The function as 1010 wrote it."""
    start = M1010.FORWARD_SQL.index(f"CREATE FUNCTION {name}(")
    end = M1010.FORWARD_SQL.index("\n$fn$;", start) + len("\n$fn$;\n")
    return str(M1010.FORWARD_SQL[start:end]).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


REVERSE_SQL = _of_1010("phase10_role_is_pay_deputy") + _of_1010("phase10_pay_decision_deputy")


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


def _refuse_while_used(schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT r.code FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE r.code = ANY(%s) ORDER BY r.code",
            [list(ROLES)],
        )
        assigned = [code for (code,) in cur.fetchall()]
        cur.execute(
            "SELECT DISTINCT r.code FROM platform_role_permission p JOIN platform_role r ON r.id = p.role_id "
            "WHERE p.permission_action = ANY(%s) AND NOT r.code = ANY(%s) ORDER BY r.code",
            [[*M1010.PERMISSIONS, *PERMISSIONS], [*M1010.ROLES, *ROLES]],
        )
        others = [code for (code,) in cur.fetchall()]
    why = []
    if assigned:
        why.append("assignments exist to the role(s) " + ", ".join(assigned))
    if others:
        why.append("the right of a deputy is also held by the role(s) " + ", ".join(others))
    if why:
        raise RuntimeError("PHASE10_DEPUTY_ROLLBACK_REFUSED: " + "; ".join(why))


def unseed(apps: Any, schema_editor: Any) -> None:
    _refuse_while_used(schema_editor)
    run = schema_editor.execute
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
        ("platform_core", "1012_phase10_pay_cancellation"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),  # last here, so its refusal is first in the reverse
    ]
