"""PHASE_10 / 10.3j: a role that reads individual pay needs a second approval (P10-D17 (a), REV-1204; PROVISIONAL,
DEC-068 default). TEMPORARY NUMBER, see 1001.

The mechanism is the one of DEC-032 (``identity/roles.py``: PENDING_APPROVAL, decided by a person who is neither
grantor nor grantee). New is only when it applies: also to a role with a permission of ``PAY_READS``, whatever the
name of the role. ``phase10_role_needs_second_approval`` is the one definition; the guard and the engine ask it.

* ``platform_role_assignment_guard`` (body of 0014) asks this function instead of its own query. The rest is
  byte-identical, so the first owner from the console still needs nobody (no owner could exist otherwise) and
  the requirement is still fixed when the assignment is created.
* New trigger ``trg_role_permission_pay_read``: a role that somebody holds, or that waits for approval, does not
  get such a permission: nobody approved these persons for pay. It has its own name, so a later matrix migration
  that switches ``trg_role_permission_guard`` off is still refused; revoke, migrate and assign again.

Forward: **refused** (``PHASE10_PAY_ROLE_NOT_APPROVED``) while a live assignment of such a role was never subject to
a second approval (assigned before this rule or after its reverse). It names the roles, nobody's name, and changes
no assignment by itself. Reverse: the old rule is back; a waiting assignment keeps waiting. No permission, grant,
role or matrix version changes. Frozen data: no application code is imported.
"""

from importlib import import_module
from typing import Any

from django.db import migrations

PAY_READS: tuple[str, ...] = ("hr.payroll.read",)
_LIST = ", ".join(f"'{action}'" for action in PAY_READS)

_v11 = import_module("platform_core.migrations.0014_dec056_owner_approval_rights").FORWARD_SQL
GUARD_REVERSE_SQL: str = _v11[_v11.index("CREATE OR REPLACE FUNCTION platform_role_assignment_guard()") :]
_OLD_RULE = """        SELECT EXISTS (SELECT 1 FROM public.platform_role_permission rp
                         JOIN public.platform_permission p ON p.action = rp.permission_action
                        WHERE rp.role_id = NEW.role_id AND p.business_approval) INTO needs_second;
"""
_NEW_RULE = """        -- P10-D17: also a role that reads individual pay
        needs_second := public.phase10_role_needs_second_approval(NEW.role_id);
"""
assert GUARD_REVERSE_SQL.count(_OLD_RULE) == 1 and GUARD_REVERSE_SQL.count("CREATE OR REPLACE") == 1
GUARD_FORWARD_SQL = GUARD_REVERSE_SQL.replace(_OLD_RULE, _NEW_RULE)

FORWARD_SQL = f"""
CREATE FUNCTION phase10_role_needs_second_approval(p_role_id uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.platform_role_permission rp
                     JOIN public.platform_permission p ON p.action = rp.permission_action
                    WHERE rp.role_id = p_role_id AND (p.business_approval OR p.action IN ({_LIST})));
$fn$;
{GUARD_FORWARD_SQL}
CREATE FUNCTION phase10_pay_read_grant_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- serialised with a new assignment, which holds the role FOR SHARE
    PERFORM 1 FROM public.platform_role WHERE id = NEW.role_id FOR NO KEY UPDATE;
    IF EXISTS (SELECT 1 FROM public.platform_role_assignment
                WHERE role_id = NEW.role_id AND status IN ('ACTIVE', 'PENDING_APPROVAL')) THEN
        RAISE EXCEPTION 'ck_role_permission_pay_read_held: a role with live assignments cannot get %', NEW.permission_action
            USING ERRCODE = 'check_violation', HINT = 'P10-D17: revoke the assignments and grant the role again afterwards.';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_role_permission_pay_read BEFORE INSERT OR UPDATE ON public.platform_role_permission
    FOR EACH ROW WHEN (NEW.permission_action IN ({_LIST})) EXECUTE FUNCTION phase10_pay_read_grant_guard();
"""  # noqa: S608 - frozen constants
REVERSE_SQL = f"""
DROP TRIGGER IF EXISTS trg_role_permission_pay_read ON public.platform_role_permission;
DROP FUNCTION IF EXISTS phase10_pay_read_grant_guard();
{GUARD_REVERSE_SQL}
DROP FUNCTION IF EXISTS phase10_role_needs_second_approval(uuid);
"""
# live, a role that reads pay, never subject to a second approval; the console bootstrap of the owner is exempt
UNAPPROVED = """
SELECT DISTINCT r.code FROM public.platform_role_assignment a JOIN public.platform_role r ON r.id = a.role_id
 WHERE a.status IN ('ACTIVE', 'PENDING_APPROVAL') AND NOT a.requires_second_approval
   AND NOT (a.granted_via = 'CONSOLE_BOOTSTRAP' AND r.code = 'owner_admin')
   AND EXISTS (SELECT 1 FROM public.platform_role_permission rp
                WHERE rp.role_id = r.id AND rp.permission_action = ANY(%s)) ORDER BY r.code
"""


def refuse_unapproved(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute("LOCK TABLE public.platform_role_assignment IN SHARE ROW EXCLUSIVE MODE")
        cur.execute(UNAPPROVED, [list(PAY_READS)])
        roles = [code for (code,) in cur.fetchall()]
    if roles:
        raise RuntimeError(
            f"PHASE10_PAY_ROLE_NOT_APPROVED: assigned without a second approval: {', '.join(roles)}. "
            "Revoke these assignments, migrate, and assign the role again."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1007_phase10_owner_review"),
    ]

    operations = [
        migrations.RunPython(refuse_unapproved, migrations.RunPython.noop),
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
