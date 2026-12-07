"""DEC-062 (APPROVED 2026-12-07): permission matrix v3.0 - the PHASE_03 permissions and roles (reversible, additive
seed). Source: docs/security/PERMISSION_MATRIX_DRAFT.md section 9 with the employer's three answers recorded in
control/decisions/DECISION_LOG.md (DEC-062) and DEC-029 (no SoD on the current-DXF approval). The permission ids
are the ``x-aleekhan-permission`` values of the planned PHASE_03 operations (docs/api/openapi-draft.yaml
0.9.1-draft).

* 38 permissions ``engineering.*`` / ``supply.*`` / ``toolroom.*`` / ``commercial.cliche_artwork.approve``. Flags as
  in section 9: MFA + BA + SoD on every engineering decision; ``engineering.dxf.approve`` keeps fresh MFA but has no
  SoD (DEC-029: the registrant may approve his own file) and therefore no BA (``ck_permission_ba_is_sod_and_mfa``:
  a business approval always carries SoD).
* Four new BUSINESS roles: ``engineering_officer``, ``engineering_approver``, ``supply_officer``,
  ``toolroom_keeper`` (DRAFT -> grants -> ACTIVE, ``matrix_version`` 3.0). Scope GLOBAL (grant mode SCOPE).
  No user is assigned (the owner assigns holders in user admin, DEC-003).
* DEC-062 answers: ``engineering.die_code.issue`` = engineering_approver only (no data steward);
  ``commercial.cliche_artwork.approve`` = commercial_manager only; ``engineering.package.release`` =
  engineering_approver only (Planning reads). Read as "only": the owner column of these two rows is NOT granted
  (deny by default; an extension needs an explicit employer answer - open question of 03.2).
* Re-used roles gain their section-9 cells: ``owner_admin`` (reads + the engineering decisions of the OA column,
  DEC-056 pattern), ``management_viewer``, ``commercial_manager``, ``planning_officer``,
  ``product_data_steward``; each moves to ``matrix_version`` 3.0.
* ``owner_admin`` (TECHNICAL) decides directly on seven engineering business approvals (die / cliche / jig /
  skiving revisions, change requests, packages, fabrication needs). The explicit exception of
  ``ck_role_technical_no_business_approval`` grows from the six pairs of 0022 to exactly thirteen; maker != checker
  stays (DB CHECKs on the PHASE_03 tables + engine).
* ``engineering.package.release`` is seeded although release itself is refused until PHASE_04 (DEC-063, DB guard of
  0031); the permission only names who will release.

Same owner-only bypass as 0014/0015/0017/0022/0024/0027 for the ACTIVE roles (grants and ``matrix_version`` are
frozen): the schema owner disables the guard trigger for one statement inside the migration transaction; the
runtime DB role cannot (roles_check.sh).

Reverse: removes the grants, the four roles and the 38 permissions, puts each re-used role back to its previous
version and restores the 0022 guard bodies byte-identically (empty schema diff after a round trip). Refused by
PROTECT FKs once a new role is assigned (rolling back a used matrix needs a compensation plan).
Frozen data: no application code is imported (only the frozen SQL text of migration 0022).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "3.0"
DECISION = "DEC-062"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
VIEWER = "management_viewer"
CM = "commercial_manager"
PO = "planning_officer"
PDS = "product_data_steward"
# role -> matrix version before v3.0 (0022 / 0024 / 0027)
PREVIOUS_VERSIONS: dict[str, str] = {OWNER: "2.2", VIEWER: "2.2", CM: "2.0", PO: "2.1", PDS: "2.2"}

# code -> name_fa (all BUSINESS)
ROLES: dict[str, str] = {
    "engineering_officer": "کارشناس مهندسی",
    "engineering_approver": "تأییدکننده مهندسی",
    "supply_officer": "کارشناس تأمین",
    "toolroom_keeper": "مسئول انبارک ابزار",
}
ENG, ENGA, SUPO, TRK = ROLES

# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "engineering.dxf.read": ("مشاهده فایل‌های DXF و اجراهای استخراج", False, False, False),
    "engineering.dxf.import": ("ثبت فایل DXF و اجرای استخراج", False, False, False),
    "engineering.dxf.approve": ("تعیین فایل DXF جاری (ثبت‌کننده هم مجاز است)", True, False, False),
    "engineering.die_candidate.read": ("مشاهده کاندیدهای تیغه", False, False, False),
    "engineering.die_candidate.review": ("بررسی و تفکیک کاندید تیغه", False, False, False),
    "engineering.die_tracker.read": ("مشاهده سوابق جدول پیگیری تیغه", False, False, False),
    "engineering.die_tracker.manage": ("تطبیق ردیف‌های جدول پیگیری با تیغه", False, False, False),
    "engineering.die.read": ("مشاهده مشخصات فنی تیغه", False, False, False),
    "engineering.die.manage": ("ثبت و ویرایش پیش‌نویس تیغه", False, False, False),
    "engineering.die.approve": ("تأیید نسخه و سازگاری تیغه", True, True, True),
    "engineering.die_code.issue": ("رزرو و تأیید کد ۱۴ رقمی تیغه", True, True, True),
    "engineering.cliche.read": ("مشاهده کلیشه‌ها", False, False, False),
    "engineering.cliche.manage": ("ثبت و ویرایش پیش‌نویس کلیشه", False, False, False),
    "engineering.cliche.approve": ("تأیید فنی کلیشه و رسیدگی به تعارض", True, True, True),
    "commercial.cliche_artwork.approve": ("تأیید طرح کلیشه از طرف مشتری", True, True, True),
    "engineering.jig.read": ("مشاهده مقرها", False, False, False),
    "engineering.jig.manage": ("ثبت و ویرایش پیش‌نویس مقر", False, False, False),
    "engineering.jig.approve": ("تأیید نسخه مقر", True, True, True),
    "engineering.skiving.read": ("مشاهده طرح‌های لیویس", False, False, False),
    "engineering.skiving.manage": ("ثبت و ویرایش پیش‌نویس لیویس", False, False, False),
    "engineering.skiving.approve": ("تأیید نسخه لیویس", True, True, True),
    "engineering.change.read": ("مشاهده درخواست‌های تغییر مهندسی", False, False, False),
    "engineering.change.request": ("ثبت درخواست تغییر مهندسی", False, False, False),
    "engineering.change.decide": ("تصمیم درباره درخواست تغییر مهندسی", True, True, True),
    "engineering.package.read": ("مشاهده بسته فنی", False, False, False),
    "engineering.package.manage": ("ساخت و ویرایش پیش‌نویس بسته فنی", False, False, False),
    "engineering.package.approve": ("تأیید بسته فنی", True, True, True),
    "engineering.package.release": ("انتشار بسته فنی (تا فاز ۴ قفل است)", True, True, True),
    "engineering.tool_fabrication.request": ("ثبت نیاز ساخت ابزار", False, False, False),
    "engineering.tool_fabrication.approve": ("تأیید نیاز ساخت ابزار", True, True, True),
    "engineering.tool.confirm_fit": ("تأیید فنی تطابق نسخه دریافتی ابزار", False, False, False),
    "engineering.tool_location.read": ("مشاهده محل و وضعیت نسخه‌های ابزار", False, False, False),
    "supply.tool_fabrication.read": ("مشاهده پیگیری ساخت ابزار", False, False, False),
    "supply.tool_fabrication.manage": ("پیگیری ساخت، وعده تأمین‌کننده و اعلام آمادگی", False, False, False),
    "toolroom.instance.read": ("مشاهده نسخه‌های فیزیکی ابزار", False, False, False),
    "toolroom.receipt.post": ("ثبت دریافت فیزیکی ابزار", False, False, False),
    "toolroom.instance.move": ("جابه‌جایی، تحویل و برگشت ابزار", False, False, False),
    "toolroom.instance.inspect": ("بازرسی فیزیکی و تغییر وضعیت ابزار", False, False, False),
}

ALL9 = (OWNER, VIEWER, ENG, ENGA, SUPO, TRK, CM, PO, PDS)

# action -> role codes; section 9 cell by cell (columns OA, MGT, ENG, ENGA, SUPO, TRK, CM, PO, PDS) with the
# DEC-062 answers applied (die_code.issue, cliche_artwork.approve, package.release).
GRANTS: dict[str, tuple[str, ...]] = {
    "engineering.dxf.read": (OWNER, ENG, ENGA, PO, PDS),
    "engineering.dxf.import": (ENG, ENGA),
    "engineering.dxf.approve": (OWNER, ENGA),
    "engineering.die_candidate.read": (OWNER, ENG, ENGA, PDS),
    "engineering.die_candidate.review": (ENG, ENGA),
    "engineering.die_tracker.read": (OWNER, ENG, ENGA, SUPO, TRK, PO, PDS),
    "engineering.die_tracker.manage": (ENG, ENGA, PDS),
    "engineering.die.read": ALL9,
    "engineering.die.manage": (ENG, ENGA),
    "engineering.die.approve": (OWNER, ENGA),
    "engineering.die_code.issue": (ENGA,),
    "engineering.cliche.read": ALL9,
    "engineering.cliche.manage": (ENG, ENGA),
    "engineering.cliche.approve": (OWNER, ENGA),
    "commercial.cliche_artwork.approve": (CM,),
    "engineering.jig.read": (OWNER, VIEWER, ENG, ENGA, SUPO, TRK, PO, PDS),
    "engineering.jig.manage": (ENG, ENGA),
    "engineering.jig.approve": (OWNER, ENGA),
    "engineering.skiving.read": (OWNER, VIEWER, ENG, ENGA, SUPO, TRK, PO, PDS),
    "engineering.skiving.manage": (ENG, ENGA),
    "engineering.skiving.approve": (OWNER, ENGA),
    "engineering.change.read": (OWNER, VIEWER, ENG, ENGA, CM, PO, PDS),
    "engineering.change.request": (ENG, ENGA, PO),
    "engineering.change.decide": (OWNER, ENGA),
    "engineering.package.read": ALL9,
    "engineering.package.manage": (ENG, ENGA),
    "engineering.package.approve": (OWNER, ENGA),
    "engineering.package.release": (ENGA,),
    "engineering.tool_fabrication.request": (ENG, ENGA),
    "engineering.tool_fabrication.approve": (OWNER, ENGA),
    "engineering.tool.confirm_fit": (ENG, ENGA),
    "engineering.tool_location.read": ALL9,
    "supply.tool_fabrication.read": (OWNER, VIEWER, ENG, ENGA, SUPO, TRK, PO),
    "supply.tool_fabrication.manage": (SUPO,),
    "toolroom.instance.read": (OWNER, VIEWER, SUPO, TRK, PO),
    "toolroom.receipt.post": (TRK,),
    "toolroom.instance.move": (TRK,),
    "toolroom.instance.inspect": (TRK,),
}

V20_OWNER_BA = (
    "'platform.workflow.approval.decide', 'platform.document.approve', 'platform.config.parameter.publish',\n"
    "           'identity.code_rule.approve', 'commercial.order.confirm', 'commercial.change.decide'"
)
V30_OWNER_BA = (
    "'platform.workflow.approval.decide', 'platform.document.approve', 'platform.config.parameter.publish',\n"
    "           'identity.code_rule.approve', 'commercial.order.confirm', 'commercial.change.decide',\n"
    "           'engineering.die.approve', 'engineering.cliche.approve', 'engineering.jig.approve',\n"
    "           'engineering.skiving.approve', 'engineering.change.decide', 'engineering.package.approve',\n"
    "           'engineering.tool_fabrication.approve'"
)

_v20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
REVERSE_SQL: str = _v20.FORWARD_SQL  # the guard bodies as 0022 left them (byte-identical)
assert REVERSE_SQL.count(V20_OWNER_BA) == 3
FORWARD_SQL = (
    REVERSE_SQL.replace(V20_OWNER_BA, V30_OWNER_BA)
    .replace(
        "-- DEC-003; explicit exception DEC-056 + DEC-057 (matrix v2.0): owner_admin holds exactly these six",
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 (matrix v3.0): owner_admin holds exactly these 13",
    )
    .replace(
        "order confirm, change decide only).",
        "order confirm, change decide, seven PHASE_03 engineering decisions only).",
    )
)
assert FORWARD_SQL.count(V30_OWNER_BA) == 3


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
    if not _owner_like(apps, db):  # PHASE_01/02 catalogue not seeded (keeps the migration total)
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
        ("platform_core", "0032_phase03_seed_sources"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),
    ]
