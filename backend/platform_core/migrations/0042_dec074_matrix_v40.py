"""DEC-074 (a) APPROVED (employer 2026-12-17 10:56 UTC; control/decisions/DEC-010_PACKET.md, DECISION_LOG
"employer confirms PHASE_04 decisions"): permission matrix v4.0 - the PHASE_04
permissions and roles (PHASE_04 / 04.3; reversible, additive seed). Source: docs/security/PERMISSION_MATRIX_DRAFT.md
section 12, cell by cell, with the former open cell of DEC-074 answered by the approved option (a): ``owner_admin`` does
NOT hold ``engineering.time_standard.publish`` (DEC-003: admin rights are not business approval; the owner may
assign himself ``production_manager`` explicitly, audited). The permission ids are the ``x-aleekhan-permission``
values of the planned PHASE_04 operations (docs/api/openapi-draft.yaml 0.11.0-draft).

* 25 permissions ``material.*`` / ``engineering.*``. Flags as in section 12: MFA + BA + SoD on every PHASE_04
  approval and on the publication of a standard; ``engineering.time_observation.review`` carries SoD only (decider
  != observer, data hygiene, not a business approval: no MFA, no BA); every other permission no flag.
* Two new BUSINESS roles (C-140): ``time_study_observer`` and ``production_manager`` (DRAFT -> grants -> ACTIVE,
  ``matrix_version`` 4.0). Scope GLOBAL (grant mode SCOPE). No user is assigned (DEC-003).
* Re-used roles gain their section-12 cells and move to ``matrix_version`` 4.0: ``owner_admin``,
  ``management_viewer``, ``engineering_officer``, ``engineering_approver``, ``product_data_steward``,
  ``planning_officer``, ``supply_officer``.
* ``owner_admin`` (TECHNICAL) decides directly on six PHASE_04 business approvals (OA column of section 12:
  aliases, unit conversions, BOM, OPC, standard approval, time policy). The explicit exception of
  ``ck_role_technical_no_business_approval`` grows from the 13 pairs of 0033 to exactly 19; maker != checker stays
  (DB CHECKs on the PHASE_04 tables + engine). Rule gates stay in the engine: approving an operation template,
  a waste rule, a time policy (DEC-011 (a): until the employer signs the method sheet) answer
  ``RULE_NOT_APPROVED`` whatever the grant.

Same owner-only bypass as 0033 / 0036 / 0038 for the ACTIVE roles (grants and ``matrix_version`` are frozen): the
schema owner disables the guard trigger for one statement inside the migration transaction; the runtime DB role
cannot (roles_check.sh).

Reverse: **refused** (``PHASE04_MATRIX_ROLLBACK_REFUSED``) while a user holds one of the two new roles (a used
matrix needs a compensation plan, never a silent revoke - same rule as 0041); otherwise removes the grants, the two
roles and the 25 permissions, puts each re-used role back to its previous version and restores the 0033 guard
bodies byte-identically (empty schema diff after a round trip).
Frozen data: no application code is imported (only the frozen SQL text of migration 0033).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "4.0"
DECISION = "DEC-074"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
VIEWER = "management_viewer"
ENG = "engineering_officer"
ENGA = "engineering_approver"
PDS = "product_data_steward"
PO = "planning_officer"
SUPO = "supply_officer"
# role -> matrix version before v4.0 (0033 / 0036 / 0038)
PREVIOUS_VERSIONS: dict[str, str] = {
    OWNER: "3.0",
    VIEWER: "3.0",
    ENG: "3.1",
    ENGA: "3.2",
    PDS: "3.0",
    PO: "3.0",
    SUPO: "3.0",
}

# code -> name_fa (both BUSINESS, C-140)
ROLES: dict[str, str] = {
    "time_study_observer": "ناظر زمان‌سنجی",
    "production_manager": "مدیر تولید",
}
TSO, PM = ROLES

_BA = (True, True, True)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "material.master.read": ("مشاهده مستر مواد (بدون موجودی)", *_NONE),
    "material.alias.propose": ("پیشنهاد نام مستعار مواد", *_NONE),
    "material.alias.approve": ("تأیید نام مستعار مواد", *_BA),
    "material.uom_conversion.propose": ("پیشنهاد ضریب تبدیل واحد", *_NONE),
    "material.uom_conversion.approve": ("تأیید ضریب تبدیل واحد", *_BA),
    "engineering.bom.read": ("مشاهده ساختار مواد (BOM)", *_NONE),
    "engineering.bom.manage": ("ساخت و ویرایش پیش‌نویس BOM", *_NONE),
    "engineering.bom_reference.manage": ("مدیریت نقش‌ها، رنگ، پرداخت و چاپ مواد", *_NONE),  # noqa: RUF001 - Persian text
    "engineering.bom.approve": ("تأیید نسخه BOM", *_BA),
    "engineering.opc.read": ("مشاهده مسیر عملیات (OPC)", *_NONE),
    "engineering.opc.manage": ("ساخت و ویرایش پیش‌نویس OPC", *_NONE),
    "engineering.opc_reference.manage": ("مدیریت کلاس منابع و الگوی عملیات", *_NONE),
    "engineering.opc.approve": ("تأیید نسخه OPC", *_BA),
    "engineering.time_study.read": ("مشاهده مطالعه زمان (بدون هویت اپراتور)", *_NONE),
    "engineering.time_study.manage": ("برنامه‌ریزی، شروع، بستن و لغو مطالعه زمان", *_NONE),
    "engineering.time_observation.record": ("ثبت مشاهده خام زمان و اصلاحیه", *_NONE),
    "engineering.time_observation.review": ("تصمیم درباره حذف مشاهده از تحلیل", False, False, True),
    "engineering.time_standard.read": ("مشاهده زمان استاندارد", *_NONE),
    "engineering.time_standard.manage": ("پیش‌نویس زمان استاندارد از مطالعه بسته‌شده", *_NONE),
    "engineering.time_standard.approve": ("تأیید یا رد زمان استاندارد", *_BA),
    "engineering.time_standard.publish": ("انتشار زمان استاندارد تأییدشده", *_BA),
    "engineering.time_policy.manage": ("پیش‌نویس روش زمان‌سنجی", *_NONE),
    "engineering.time_policy.approve": ("تأیید روش زمان‌سنجی", *_BA),
    "engineering.production_sheet.read": ("مشاهده برگه تولید و لیست برش", *_NONE),
    "engineering.production_sheet.issue": ("صدور برگه تولید برای سریال", *_NONE),
}

# action -> role codes; section 12 cell by cell (columns OA, MGT, ENG, ENGA, TSO, PM, PDS, PO, SUPO)
GRANTS: dict[str, tuple[str, ...]] = {
    "material.master.read": (OWNER, VIEWER, ENG, ENGA, PM, PDS, PO, SUPO),
    "material.alias.propose": (ENG, ENGA, PDS),
    "material.alias.approve": (OWNER, ENGA),
    "material.uom_conversion.propose": (ENG, ENGA, PDS),
    "material.uom_conversion.approve": (OWNER, ENGA),
    "engineering.bom.read": (OWNER, VIEWER, ENG, ENGA, PM, PDS, PO, SUPO),
    "engineering.bom.manage": (ENG, ENGA),
    "engineering.bom_reference.manage": (ENG, ENGA, PDS),
    "engineering.bom.approve": (OWNER, ENGA),
    "engineering.opc.read": (OWNER, VIEWER, ENG, ENGA, TSO, PM, PO),
    "engineering.opc.manage": (ENG, ENGA),
    "engineering.opc_reference.manage": (ENG, ENGA),
    "engineering.opc.approve": (OWNER, ENGA),
    "engineering.time_study.read": (OWNER, VIEWER, ENG, ENGA, TSO, PM),
    "engineering.time_study.manage": (ENG, ENGA),
    "engineering.time_observation.record": (ENG, TSO),
    "engineering.time_observation.review": (ENGA, PM),
    "engineering.time_standard.read": (OWNER, VIEWER, ENG, ENGA, TSO, PM, PO),
    "engineering.time_standard.manage": (ENG, ENGA),
    "engineering.time_standard.approve": (OWNER, ENGA),
    "engineering.time_standard.publish": (PM,),
    "engineering.time_policy.manage": (ENG, ENGA),
    "engineering.time_policy.approve": (OWNER, ENGA, PM),
    "engineering.production_sheet.read": (OWNER, VIEWER, ENG, ENGA, PM, PO, SUPO),
    "engineering.production_sheet.issue": (PO,),
}

V30_OWNER_BA = (
    "'platform.workflow.approval.decide', 'platform.document.approve', 'platform.config.parameter.publish',\n"
    "           'identity.code_rule.approve', 'commercial.order.confirm', 'commercial.change.decide',\n"
    "           'engineering.die.approve', 'engineering.cliche.approve', 'engineering.jig.approve',\n"
    "           'engineering.skiving.approve', 'engineering.change.decide', 'engineering.package.approve',\n"
    "           'engineering.tool_fabrication.approve'"
)
V40_OWNER_BA = (
    V30_OWNER_BA + ",\n"
    "           'material.alias.approve', 'material.uom_conversion.approve', 'engineering.bom.approve',\n"
    "           'engineering.opc.approve', 'engineering.time_standard.approve', 'engineering.time_policy.approve'"
)

_v30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
REVERSE_SQL: str = _v30.FORWARD_SQL  # the guard bodies as 0033 left them (byte-identical)
assert REVERSE_SQL.count(V30_OWNER_BA) == 3
FORWARD_SQL = (
    REVERSE_SQL.replace(V30_OWNER_BA, V40_OWNER_BA)
    .replace(
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 (matrix v3.0): owner_admin holds exactly these 13",
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 + DEC-074 (matrix v4.0): owner_admin holds exactly these 19",
    )
    .replace(
        "order confirm, change decide, seven PHASE_03 engineering decisions only).",
        "order confirm, change decide, seven PHASE_03 engineering and six PHASE_04 decisions only).",
    )
)
assert FORWARD_SQL.count(V40_OWNER_BA) == 3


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
            "PHASE04_MATRIX_ROLLBACK_REFUSED: users hold the matrix v4.0 role(s) "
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
        ("platform_core", "0041_phase04_seed_catalogue"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),
    ]
