"""PHASE_10 / 10.3p (REV-1566): a deputy for pay holds none of the three approval stages. TEMPORARY NUMBER, see 1001.

Nobody decides two stages of one request. So a deputy who also holds a stage can block the very request he was named
for: the owner as deputy of the HR manager decides the HR stage and then cannot decide his own. Therefore the SECOND of
the two assignments is refused, in both orders:

* ``phase10_pay_deputy_clash(user, role, assignment)``: the one definition, asked by the engine and the guard. It looks at
  the rights of the roles and not at their names, so the role of the owner counts. An assignment counts while it is
  ACTIVE or waits for approval, has not ended, and is GLOBAL: with another scope neither right has an effect.
* ``trg_role_assignment_pay_deputy`` on ``platform_role_assignment``: ``ck_role_assignment_pay_deputy_holds_stage``. It runs
  after the guard of 0014, which serialises the assignments of one user.

The rights of an ACTIVE role change only in a migration. One that gives a stage or a deputy right to a role which people
already hold has to ask for such persons itself, as this one does.

Forward: **refused** (``PHASE10_DEPUTY_HOLDS_STAGE``, names the roles and no person) while somebody is both. Changes no row, no
permission and no role; the matrix stays 10.4. Reverse: trigger and functions go; nothing is lost. **Refused**
(``PHASE10_DEPUTY_ROLLBACK_REFUSED``) while a role outside the matrix, also a draft, holds a deputy right: 1013 asks that too,
but as the newest migration this one is the first step of every way back, so nothing is undone before the answer (REV-1526).
Frozen: no application code is imported.
"""

from typing import Any

from django.db import migrations

STAGES = ("hr.payroll_performance.decide", "hr.payroll_hr.decide", "hr.payroll_management.decide")
DEPUTIES = ("hr.payroll_performance.deputise", "hr.payroll_hr.deputise", "hr.payroll_management.deputise")

DEPUTY_ROLES = ("pay_deputy_production", "pay_deputy_hr", "pay_deputy_owner")  # 1010, 1013


def _list(actions: tuple[str, ...]) -> str:
    return ", ".join(f"'{a}'" for a in actions)


FORWARD_SQL = f"""
CREATE FUNCTION phase10_pay_deputy_clash(p_user_id uuid, p_role_id uuid, p_assignment_id uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH held AS (
        SELECT p_role_id AS role_id, true AS asked
        UNION ALL
        SELECT a.role_id, false FROM public.platform_role_assignment a
         WHERE a.user_id = p_user_id AND a.id IS DISTINCT FROM p_assignment_id AND a.scope_kind = 'GLOBAL'
           AND a.status IN ('ACTIVE', 'PENDING_APPROVAL')
           AND (a.valid_to IS NULL OR a.valid_to > statement_timestamp())
    ), rights AS (
        SELECT h.asked, rp.permission_action IN ({_list(DEPUTIES)}) AS deputy
          FROM held h JOIN public.platform_role_permission rp ON rp.role_id = h.role_id
         WHERE rp.permission_action IN ({_list(DEPUTIES + STAGES)})
    )
    -- the asked role is part of it: whoever is both already does not lose his other roles
    SELECT EXISTS (SELECT 1 FROM rights x JOIN rights y ON x.deputy <> y.deputy WHERE x.asked);
$fn$;
CREATE FUNCTION phase10_role_assignment_pay_deputy() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.scope_kind = 'GLOBAL' AND NEW.status IN ('ACTIVE', 'PENDING_APPROVAL')
       AND (NEW.valid_to IS NULL OR NEW.valid_to > statement_timestamp())
       AND public.phase10_pay_deputy_clash(NEW.user_id, NEW.role_id, NEW.id) THEN
        RAISE EXCEPTION 'ck_role_assignment_pay_deputy_holds_stage: a deputy for pay holds none of the three approval stages'
            USING ERRCODE = 'check_violation', HINT = 'REV-1566: revoke the other role first, or name somebody else.';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_role_assignment_pay_deputy BEFORE INSERT OR UPDATE ON public.platform_role_assignment
    FOR EACH ROW EXECUTE FUNCTION phase10_role_assignment_pay_deputy();
"""  # noqa: S608 - frozen constants
REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_role_assignment_pay_deputy ON public.platform_role_assignment;
DROP FUNCTION IF EXISTS phase10_role_assignment_pay_deputy();
DROP FUNCTION IF EXISTS phase10_pay_deputy_clash(uuid, uuid, uuid);
"""


def refuse_while_somebody_is_both(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT r.code FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE a.scope_kind = 'GLOBAL' AND a.status IN ('ACTIVE', 'PENDING_APPROVAL') "
            "AND (a.valid_to IS NULL OR a.valid_to > statement_timestamp()) "
            "AND phase10_pay_deputy_clash(a.user_id, a.role_id, a.id) ORDER BY r.code"
        )
        roles = [code for (code,) in cur.fetchall()]
    if roles:
        raise RuntimeError(
            "PHASE10_DEPUTY_HOLDS_STAGE: one person is a deputy for pay and holds an approval stage, through the roles "
            + ", ".join(roles)
            + "; revoke one of them first"
        )


def refuse_while_another_role_is_a_deputy(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT r.code FROM platform_role_permission p JOIN platform_role r ON r.id = p.role_id "
            "WHERE p.permission_action = ANY(%s) AND NOT r.code = ANY(%s) ORDER BY r.code",
            [list(DEPUTIES), list(DEPUTY_ROLES)],
        )
        others = [code for (code,) in cur.fetchall()]
    if others:
        raise RuntimeError(
            "PHASE10_DEPUTY_ROLLBACK_REFUSED: the right of a deputy is also held by the role(s) "
            + ", ".join(others)
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1014_phase10_group_time"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(refuse_while_somebody_is_both, refuse_while_another_role_is_a_deputy),
    ]
