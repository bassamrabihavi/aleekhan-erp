"""DEC-084 (= N5-1 (a), PROVISIONAL under DEC-068, 2026-12-19 13:42 UTC; control/decisions/DECISION_LOG.md
"PHASE_05 decisions PROVISIONAL"): permission matrix v5.0 - the PHASE_05 permissions and roles (PHASE_05 /
05.2;
reversible, additive seed). Source: docs/security/PERMISSION_MATRIX_DRAFT.md section 13, cell by cell. The
permission
ids are the ``x-aleekhan-permission`` values of the planned PHASE_05 operations (docs/api/openapi-draft.yaml
0.13.0-draft, ``x-aleekhan-step: '05.4'``). A later employer answer wins (a new matrix version, never an
edit).

* 29 permissions ``planning.*`` / ``resource.*`` / ``maintenance.*``. Flags as in section 13: MFA + BA + SoD
  on the
  eight approvals (program, scenario run, transfer, estimate, FastTrack, calendar, skill, machine slots);
  ``planning.schedule.apply`` carries MFA only (the business approval already happened on the run); every
  other
  permission no flag.
* Three new BUSINESS roles: ``planning_manager``, ``maintenance_officer``, ``line_supervisor`` (DRAFT ->
  grants ->
  ACTIVE, ``matrix_version`` 5.0). Grant mode SCOPE; the line supervisor's LINE scope is an ``ORG_UNIT``
  assignment of
  the line's org unit (``resource_line.org_unit_id``) given by the owner. **No user is assigned (DEC-003).**
* Re-used roles gain their section-13 cells and move to ``matrix_version`` 5.0: ``owner_admin``,
  ``management_viewer``, ``planning_officer``, ``production_manager``, ``commercial_manager``. ``employee``,
  ``security_auditor``, ``it_ops`` and every other role hold no PHASE_05 permission (``it_ops`` keeps the
  PHASE_01
  job controls of page 36 for ``capacity_solve``).
* ``owner_admin`` (TECHNICAL) decides directly on seven PHASE_05 business approvals (OA column of section 13:
  program, scenario run, transfer, FastTrack, calendar, skill, machine slots - never estimates, never apply,
  never
  planned absences). The explicit exception of ``ck_role_technical_no_business_approval`` grows from the 19
  pairs of
  0042 to exactly 26; maker != checker stays (DB CHECKs / triggers of 0046 / 0047 + engine). Rule gates stay
  in the
  engine: a guard whose rule is not approved answers ``RULE_NOT_APPROVED`` whatever the grant.

Same owner-only bypass as 0033 / 0036 / 0038 / 0042 for the ACTIVE roles (grants and ``matrix_version`` are
frozen):
the schema owner disables the guard trigger for one statement inside the migration transaction; the runtime DB
role
cannot (roles_check.sh).

Reverse: **refused** (``PHASE05_MATRIX_ROLLBACK_REFUSED``) while a user holds one of the three new roles
(never a
silent revoke); otherwise removes the grants, the three roles and the 29 permissions, puts each re-used role
back to
its previous version and restores the 0042 guard bodies byte-identically (empty schema diff after a round
trip).
Frozen data: no application code is imported (only the frozen SQL text of migration 0042).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "5.0"
DECISION = "DEC-084"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
VIEWER = "management_viewer"
PO = "planning_officer"
PM = "production_manager"
CM = "commercial_manager"
# role -> matrix version before v5.0 (0042 / 0033)
PREVIOUS_VERSIONS: dict[str, str] = {OWNER: "4.0", VIEWER: "4.0", PO: "4.0", PM: "4.0", CM: "3.0"}

# code -> name_fa (all BUSINESS)
ROLES: dict[str, str] = {
    "planning_manager": "مدیر برنامه‌ریزی",
    "maintenance_officer": "کارشناس نگهداری و تعمیرات",
    "line_supervisor": "سرپرست خط",
}
PLM, MNT, LSUP = ROLES

_BA = (True, True, True)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "planning.program.read": ("مشاهده برنامه‌ها، پیش‌بینی و تقاضای تجمیعی", *_NONE),
    "planning.program.manage": ("ساخت برنامه، نسخه، خطوط پیش‌بینی و مصرف پیش‌بینی", *_NONE),
    "planning.program.approve": ("تأیید یا رد نسخه برنامه", *_BA),
    "planning.demand.read": ("مشاهده تقاضای قطعی", *_NONE),
    "planning.capacity.read": ("مشاهده ظرفیت در دسترس و غربال ظرفیت", *_NONE),
    "planning.scenario.read": ("مشاهده سناریو، اجرا، تخصیص و تعارض", *_NONE),
    "planning.scenario.manage": ("ساخت سناریو، انتقال منابع، برآورد و اجرای حل‌کننده", *_NONE),
    "planning.scenario.approve": ("تأیید یا رد نتیجه اجرای سناریو", *_BA),
    "planning.schedule.read": ("مشاهده برنامه زمان‌بندی متعهد و تعهدها", *_NONE),
    "planning.schedule.apply": ("اعمال اجرای تأییدشده به‌عنوان برنامه متعهد", True, False, False),
    "planning.transfer.approve": ("تأیید یا رد انتقال منابع بین خطوط", *_BA),
    "planning.estimate.approve": ("تأیید یا رد برآورد برنامه‌ریزی (فقط سناریو)", *_BA),
    "planning.fasttrack.request": ("درخواست یا انصراف از مسیر سریع", *_NONE),
    "planning.fasttrack.approve": ("تأیید یا رد مسیر سریع", *_BA),
    "resource.line.read": ("مشاهده خطوط تولید", *_NONE),
    "resource.line.manage": ("مدیریت خطوط تولید (بدون عدد ظرفیت)", *_NONE),
    "resource.calendar.read": ("مشاهده تقویم کاری", *_NONE),
    "resource.calendar.manage": ("پیش‌نویس تقویم کاری", *_NONE),
    "resource.calendar.approve": ("تأیید یا رد نسخه تقویم کاری", *_BA),
    "resource.workforce.read": ("مشاهده فهرست نفرات برنامه‌ریزی و تخصیص شیفت", *_NONE),
    "resource.workforce.manage": ("مدیریت نفرات برنامه‌ریزی، پیشنهاد مهارت و تخصیص شیفت", *_NONE),
    "resource.skill.approve": ("تأیید، رد یا لغو اعتبار مهارت", *_BA),
    "resource.absence.read": ("مشاهده غیبت برنامه‌ریزی‌شده (فقط نوع و بازه)", *_NONE),
    "resource.absence.manage": ("ثبت یا لغو غیبت برنامه‌ریزی‌شده", *_NONE),
    "maintenance.machine.read": ("مشاهده ماشین‌ها و توقف‌ها", *_NONE),
    "maintenance.machine.manage": ("ثبت، ویرایش و از رده خارج کردن ماشین", *_NONE),
    "maintenance.machine.approve": ("تأیید تعداد جایگاه موازی ماشین", *_BA),
    "maintenance.downtime.record": ("ثبت، ویرایش یا لغو توقف ماشین", *_NONE),
    "maintenance.downtime.release": ("آزادسازی ماشین برای تولید", *_NONE),
}

# action -> role codes; section 13 cell by cell (columns OA, MGT, PO, PLM, PM, MNT, LSUP, CM)
GRANTS: dict[str, tuple[str, ...]] = {
    "planning.program.read": (OWNER, VIEWER, PO, PLM, PM, CM),
    "planning.program.manage": (PO, PLM),
    "planning.program.approve": (OWNER, PLM),
    "planning.demand.read": (OWNER, VIEWER, PO, PLM, PM, LSUP, CM),
    "planning.capacity.read": (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP),
    "planning.scenario.read": (OWNER, VIEWER, PO, PLM, PM, LSUP),
    "planning.scenario.manage": (PO, PLM, LSUP),
    "planning.scenario.approve": (OWNER, PLM),
    "planning.schedule.read": (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP, CM),
    "planning.schedule.apply": (PO, PLM),
    "planning.transfer.approve": (OWNER, PLM),
    "planning.estimate.approve": (PLM,),
    "planning.fasttrack.request": (PO, PLM, CM),
    "planning.fasttrack.approve": (OWNER, PLM),
    "resource.line.read": (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP),
    "resource.line.manage": (PLM, PM),
    "resource.calendar.read": (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP),
    "resource.calendar.manage": (PLM, PM),
    "resource.calendar.approve": (OWNER, PM),
    "resource.workforce.read": (OWNER, PO, PLM, PM, LSUP),
    "resource.workforce.manage": (PLM, PM),
    "resource.skill.approve": (OWNER, PM),
    "resource.absence.read": (PO, PLM, PM, LSUP),
    "resource.absence.manage": (PM, LSUP),
    "maintenance.machine.read": (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP),
    "maintenance.machine.manage": (MNT,),
    "maintenance.machine.approve": (OWNER, PM),
    "maintenance.downtime.record": (PM, MNT, LSUP),
    "maintenance.downtime.release": (PM, MNT),
}

V40_OWNER_BA = (
    "'platform.workflow.approval.decide', 'platform.document.approve', 'platform.config.parameter.publish',\n"
    "           'identity.code_rule.approve', 'commercial.order.confirm', 'commercial.change.decide',\n"
    "           'engineering.die.approve', 'engineering.cliche.approve', 'engineering.jig.approve',\n"
    "           'engineering.skiving.approve', 'engineering.change.decide', 'engineering.package.approve',\n"
    "           'engineering.tool_fabrication.approve',\n"
    "           'material.alias.approve', 'material.uom_conversion.approve', 'engineering.bom.approve',\n"
    "           'engineering.opc.approve', 'engineering.time_standard.approve', 'engineering.time_policy.approve'"
)
V50_OWNER_BA = (
    V40_OWNER_BA + ",\n"
    "           'planning.program.approve', 'planning.scenario.approve', 'planning.transfer.approve',\n"
    "           'planning.fasttrack.approve', 'resource.calendar.approve', 'resource.skill.approve',\n"
    "           'maintenance.machine.approve'"
)

_v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
REVERSE_SQL: str = _v40.FORWARD_SQL  # the guard bodies as 0042 left them (byte-identical)
assert REVERSE_SQL.count(V40_OWNER_BA) == 3
FORWARD_SQL = (
    REVERSE_SQL.replace(V40_OWNER_BA, V50_OWNER_BA)
    .replace(
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 + DEC-074 (matrix v4.0): owner_admin holds exactly these 19",
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 + DEC-074 + DEC-084 (matrix v5.0): owner_admin holds exactly these 26",
    )
    .replace(
        "order confirm, change decide, seven PHASE_03 engineering and six PHASE_04 decisions only).",
        "order confirm, change decide, seven PHASE_03 engineering, six PHASE_04 and seven PHASE_05 decisions only).",
    )
)
assert FORWARD_SQL.count(V50_OWNER_BA) == 3


def _owner_like(apps: Any, db: str) -> bool:
    role = apps.get_model("platform_core", "Role")
    return bool(
        role.objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS)).count() == len(PREVIOUS_VERSIONS)
    )


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    permission = apps.get_model("platform_core", "Permission")
    role = apps.get_model("platform_core", "Role")
    role_permission = apps.get_model("platform_core", "RolePermission")
    for action, (desc, mfa, ba, sod) in PERMISSIONS.items():
        permission.objects.using(db).create(
            action=action,
            module=action.split(".")[0],
            description_fa=desc,
            sensitivity="",
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=DECISION,
        )
    new_roles = {
        code: role.objects.using(db).create(
            code=code, name_fa=name, kind="BUSINESS", status="DRAFT", decision_id=DECISION, provenance=SEED
        )
        for code, name in ROLES.items()
    }
    for action, codes in GRANTS.items():
        for code in codes:
            if code in new_roles:
                role_permission.objects.using(db).create(
                    role=new_roles[code], permission_id=action, grant_mode="SCOPE", max_sensitivity=""
                )
    role.objects.using(db).filter(code__in=list(ROLES)).update(status="ACTIVE", matrix_version=MATRIX_VERSION)
    if not _owner_like(apps, db):  # earlier catalogue not seeded (keeps the migration total)
        return
    # existing ACTIVE roles: owner-only bypass of the frozen-grant guard (one statement, this transaction)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in GRANTS.items():
        for code in codes:
            if code in PREVIOUS_VERSIONS:
                role_permission.objects.using(db).create(
                    role=role.objects.using(db).get(code=code),
                    permission_id=action,
                    grant_mode="SCOPE",
                    max_sensitivity="",
                )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS)).update(matrix_version=MATRIX_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def unseed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    role = apps.get_model("platform_core", "Role")
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT r.code FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE r.code = ANY(%s) GROUP BY r.code ORDER BY r.code",
            [list(ROLES)],
        )
        assigned = [row[0] for row in cur.fetchall()]
    if assigned:
        raise RuntimeError(
            "PHASE05_MATRIX_ROLLBACK_REFUSED: users hold the matrix v5.0 role(s) "
            + ", ".join(assigned)
            + " (revoke them through user admin first; never a silent revoke)"
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role_permission WHERE permission_action = ANY(%s)", [list(PERMISSIONS)]
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    # raw DELETE: the ORM collector of the historical models cannot follow the reverse relations here
    schema_editor.execute(
        "DELETE FROM platform_role WHERE code = ANY(%s) AND provenance = %s", [list(ROLES), SEED]
    )
    if _owner_like(apps, db):
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        for code, version in PREVIOUS_VERSIONS.items():
            role.objects.using(db).filter(code=code).update(matrix_version=version)
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
    schema_editor.execute("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0048_phase05_seed_catalogue"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),
    ]
