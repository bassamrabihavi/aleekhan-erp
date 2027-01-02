"""DEC-094 (= N6-1 (a), APPROVED by the employer, card 2026-12-22 06:40 UTC; control/decisions/DECISION_LOG.md):
permission matrix v6.0 - the PHASE_06 permissions and roles (PHASE_06 / 06.2; reversible, additive seed). Source:
docs/security/PERMISSION_MATRIX_DRAFT.md section 14, cell by cell. The permission ids are the
``x-aleekhan-permission`` values of the planned PHASE_06 operations (docs/api/openapi-draft.yaml 0.16.0-draft,
``x-aleekhan-step: '06.4'``). A later employer answer is a new matrix version, never an edit.

* 37 permissions ``warehouse.*`` / ``integration.*`` / ``qa.*`` / ``supply.*``. Flags as in section 14: MFA + BA +
  SoD on the six approvals / postings (snapshot account, import-profile approve, reconciliation sign-off, opening
  balance, count approve, requisition approve) and on the two QA decisions (hold release, lot grade): section 14
  lists those two as "MFA, BA" only, but the approved DB CHECK ``ck_permission_ba_is_sod_and_mfa`` (DEC-032: a
  business approval is always maker != checker with MFA) makes every BA row SoD - the stricter reading; the engine
  (06.3) names the maker of each (open point in the 06.2 report). Every other permission no flag. The MFA set
  equals the one pinned by ``test_api_contract_planned_phase06.py``.
* Five new BUSINESS roles: ``warehouse_officer``, ``warehouse_manager``, ``qa_inspector``, ``supply_manager``,
  ``data_integration_officer`` (DRAFT -> grants -> ACTIVE, ``matrix_version`` 6.0). Grant mode SCOPE (section 14:
  GLOBAL scope, one material warehouse). **No user is assigned (DEC-003).**
* Re-used roles gain their section-14 cells and move to ``matrix_version`` 6.0: ``owner_admin``,
  ``management_viewer``, ``planning_officer``, ``production_manager``, ``commercial_manager``, ``supply_officer``.
  ``employee``, ``security_auditor``, ``it_ops``, ``toolroom_keeper`` and every other role hold no PHASE_06
  permission.
* Separation of duty (Gate d, STATE_EVENT l.26): Supply never posts a physical receipt / move / issue; Warehouse
  never releases a QA hold; maker != checker stays in the engine (06.3, ``SELF_APPROVAL_FORBIDDEN``) and in the
  0052 DB guards (snapshot accounter != batch uploader).
* **Withheld grants** (``WITHHELD``): the five permissions whose EVERY planned operation is blocked by a decision
  that is still OPEN (``x-aleekhan-blocked-by``: DEC-015 stock meaning, DEC-017 units) are seeded as catalogue rows
  with their flags but granted to nobody - ``warehouse.receipt.post``, ``warehouse.issue.post``,
  ``warehouse.opening.post``, ``qa.material_hold.release``, ``supply.requirement.run``. Their section-14 cells stay
  in ``MATRIX`` and are granted by a later matrix version once those decisions close. A permission with at least one
  unblocked operation is granted; its blocked operations are refused by the engine (``RULE_NOT_APPROVED``) whatever
  the grant, as 0049 did for the PHASE_05 rows marked BLOCKED.
* ``owner_admin`` (TECHNICAL) decides directly on five PHASE_06 business approvals (OA column of section 14:
  snapshot account, import-profile approve, reconciliation sign-off, count approve, requisition approve; the opening
  balance cell is withheld; never a posting, never a QA release or grade). The explicit exception of
  ``ck_role_technical_no_business_approval`` grows from the 26 pairs of 0049 to exactly 31.

Same owner-only bypass as 0033 / 0042 / 0049 for the ACTIVE roles (grants and ``matrix_version`` are frozen): the
schema owner disables the guard trigger for one statement inside the migration transaction; the runtime DB role
cannot (roles_check.sh).

Reverse: **refused** (``PHASE06_MATRIX_ROLLBACK_REFUSED``) while a user holds one of the five new roles (never a
silent revoke); otherwise removes the grants, the five roles and the 37 permissions, puts each re-used role back to
its previous version and restores the 0049 guard bodies byte-identically (empty schema diff after a round trip).
Frozen data: no application code is imported (only the frozen SQL text of migration 0049).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "6.0"
DECISION = "DEC-094"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
VIEWER = "management_viewer"
PO = "planning_officer"
PM = "production_manager"
CM = "commercial_manager"
SUPO = "supply_officer"
# role -> matrix version before v6.0 (0049 / 0042)
PREVIOUS_VERSIONS: dict[str, str] = {
    OWNER: "5.0",
    VIEWER: "5.0",
    PO: "5.0",
    PM: "5.0",
    CM: "5.0",
    SUPO: "4.0",
}

# code -> name_fa (all BUSINESS)
ROLES: dict[str, str] = {
    "warehouse_officer": "کارشناس انبار مواد",
    "warehouse_manager": "مدیر انبار مواد",
    "qa_inspector": "بازرس کنترل کیفیت",
    "supply_manager": "مدیر تأمین",
    "data_integration_officer": "کارشناس یکپارچه‌سازی داده",
}
WHO, WHM, QAI, SUPM, DIO = ROLES

_FULL = (True, True, True)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "warehouse.snapshot.read": ("مشاهده Snapshotهای راهکاران با تاریخ و تازگی", *_NONE),
    "warehouse.snapshot.account": ("ثبت یا رد Snapshot راهکاران (نه بارگذار)", *_FULL),
    "integration.import.read": ("مشاهده پروفایل، دسته، یافته و ردیف‌های ورود", *_NONE),
    "integration.import.upload": ("بارگذاری، اعتبارسنجی یا رد دسته ورود", *_NONE),
    "integration.import_profile.manage": ("ساخت پروفایل ورود و پیشنهاد نسخه نگاشت", *_NONE),
    "integration.import_profile.approve": ("تأیید نسخه پروفایل ورود (نه پیشنهاددهنده)", *_FULL),
    "integration.raw_cell.read": ("مشاهده سلول‌های خام و متن فرمول", *_NONE),
    "integration.reconciliation.read": ("مشاهده تطبیق، یافته‌ها و جمع‌های کنترلی", *_NONE),
    "integration.reconciliation.manage": ("ساخت تطبیق، تصمیم یافته و درخواست اصلاح در ERP", *_NONE),
    "integration.reconciliation.signoff": ("امضای تطبیق (نه سازنده)", *_FULL),
    "warehouse.stock.read": ("مشاهده لات، دفتر موجودی، رسید، شمارش و موجودی در دسترس", *_NONE),
    "warehouse.location.manage": ("مدیریت مکان‌های انبار", *_NONE),
    "warehouse.receipt.post": ("ثبت رسید فیزیکی مواد (فقط انبار)", *_NONE),
    "warehouse.stock.move": ("جابه‌جایی موجودی بین مکان‌ها", *_NONE),
    "warehouse.issue.post": ("حواله به تولید و برگشت از تولید", *_NONE),
    "warehouse.opening.post": ("ثبت مانده افتتاحیه (نه تأییدکننده شمارش)", *_FULL),
    "warehouse.count.manage": ("شروع شمارش، ثبت ردیف و ارسال", *_NONE),
    "warehouse.count.approve": ("تأیید یا رد شمارش (نه شمارنده)", *_FULL),
    "qa.material_hold.read": ("مشاهده قرنطینه و توقف کیفی مواد", *_NONE),
    "qa.material_hold.apply": ("اعمال قرنطینه یا توقف کیفی", *_NONE),
    "qa.material_hold.release": ("آزادسازی توقف کیفی (فقط کنترل کیفیت)", *_FULL),
    "qa.material_grade.set": ("ثبت متن گرید لات", *_FULL),
    "warehouse.reservation.read": ("مشاهده تفکیک و رزرو", *_NONE),
    "warehouse.reservation.request": ("باز کردن تفکیک برای سریال", *_NONE),
    "warehouse.reservation.confirm": ("رزرو، آزادسازی رزرو و لغو تفکیک", *_NONE),
    "warehouse.gap.read": ("مشاهده پرونده‌های GAP با تاریخچه ETA", *_NONE),
    "warehouse.gap.manage": ("ثبت GAP و ارجاع به تأمین", *_NONE),
    "warehouse.gap.close": ("بستن یا لغو پرونده GAP", *_NONE),
    "supply.supplier.read": ("مشاهده تأمین‌کنندگان (بدون تماس، حساب و قیمت)", *_NONE),
    "supply.supplier.manage": ("ثبت تأمین‌کننده", *_NONE),
    "supply.requisition.read": ("مشاهده درخواست‌های خرید", *_NONE),
    "supply.requisition.manage": ("ساخت یا لغو درخواست خرید", *_NONE),
    "supply.requisition.approve": ("تأیید درخواست خرید (نه درخواست‌کننده)", *_FULL),
    "supply.order.read": ("مشاهده سفارش‌های تأمین و تاریخچه ETA", *_NONE),
    "supply.order.manage": ("پیگیری سفارش تأمین، ETA و اعلام تحویل (هرگز رسید)", *_NONE),
    "supply.requirement.read": ("مشاهده اجراهای نیاز", *_NONE),
    "supply.requirement.run": ("شروع اجرای نیاز", *_NONE),
}

# action -> role codes; section 14 cell by cell (columns OA, MGT, WHO, WHM, QAI, SUPO, SUPM, DIO, PO, PM, CM)
MATRIX: dict[str, tuple[str, ...]] = {
    "warehouse.snapshot.read": (OWNER, VIEWER, WHO, WHM, SUPO, SUPM, DIO, PO, PM),
    "warehouse.snapshot.account": (OWNER, WHM),
    "integration.import.read": (OWNER, WHO, WHM, SUPO, DIO, PO),
    "integration.import.upload": (DIO,),
    "integration.import_profile.manage": (DIO,),
    "integration.import_profile.approve": (OWNER, WHM),
    "integration.raw_cell.read": (OWNER, WHM, DIO),
    "integration.reconciliation.read": (OWNER, VIEWER, WHO, WHM, QAI, SUPO, DIO, PO, PM),
    "integration.reconciliation.manage": (WHO, WHM, DIO),
    "integration.reconciliation.signoff": (OWNER, WHM),
    "warehouse.stock.read": (OWNER, VIEWER, WHO, WHM, QAI, SUPO, SUPM, DIO, PO, PM, CM),
    "warehouse.location.manage": (WHO, WHM),
    "warehouse.receipt.post": (WHO, WHM),
    "warehouse.stock.move": (WHO, WHM),
    "warehouse.issue.post": (WHO, WHM),
    "warehouse.opening.post": (OWNER, WHM),
    "warehouse.count.manage": (WHO, WHM),
    "warehouse.count.approve": (OWNER, WHM),
    "qa.material_hold.read": (OWNER, VIEWER, WHO, WHM, QAI, SUPO, PO, PM),
    "qa.material_hold.apply": (WHO, WHM, QAI),
    "qa.material_hold.release": (QAI,),
    "qa.material_grade.set": (QAI,),
    "warehouse.reservation.read": (OWNER, VIEWER, WHO, WHM, SUPO, PO, PM, CM),
    "warehouse.reservation.request": (WHO, WHM, PO),
    "warehouse.reservation.confirm": (WHO, WHM),
    "warehouse.gap.read": (OWNER, VIEWER, WHO, WHM, SUPO, SUPM, PO, PM, CM),
    "warehouse.gap.manage": (WHO, WHM),
    "warehouse.gap.close": (WHO, WHM),
    "supply.supplier.read": (OWNER, VIEWER, WHM, SUPO, SUPM),
    "supply.supplier.manage": (SUPO, SUPM),
    "supply.requisition.read": (OWNER, VIEWER, WHO, WHM, SUPO, SUPM, PO),
    "supply.requisition.manage": (WHM, SUPO, PO),
    "supply.requisition.approve": (OWNER, SUPM),
    "supply.order.read": (OWNER, VIEWER, WHO, WHM, SUPO, SUPM, PO, PM),
    "supply.order.manage": (SUPO, SUPM),
    "supply.requirement.read": (OWNER, VIEWER, WHM, SUPO, SUPM, PO),
    "supply.requirement.run": (SUPO, PO),
}

# permission -> the OPEN decisions blocking EVERY one of its planned operations (x-aleekhan-blocked-by); granted
# by a later matrix version once they close
WITHHELD: dict[str, tuple[str, ...]] = {
    "warehouse.receipt.post": ("DEC-015", "DEC-017"),
    "warehouse.issue.post": ("DEC-015",),
    "warehouse.opening.post": ("DEC-015",),
    "qa.material_hold.release": ("DEC-015",),
    "supply.requirement.run": ("DEC-015", "DEC-017"),
}

# what this migration grants
GRANTS: dict[str, tuple[str, ...]] = {a: codes for a, codes in MATRIX.items() if a not in WITHHELD}

V50_OWNER_BA = (
    "'platform.workflow.approval.decide', 'platform.document.approve', 'platform.config.parameter.publish',\n"
    "           'identity.code_rule.approve', 'commercial.order.confirm', 'commercial.change.decide',\n"
    "           'engineering.die.approve', 'engineering.cliche.approve', 'engineering.jig.approve',\n"
    "           'engineering.skiving.approve', 'engineering.change.decide', 'engineering.package.approve',\n"
    "           'engineering.tool_fabrication.approve',\n"
    "           'material.alias.approve', 'material.uom_conversion.approve', 'engineering.bom.approve',\n"
    "           'engineering.opc.approve', 'engineering.time_standard.approve', 'engineering.time_policy.approve',\n"
    "           'planning.program.approve', 'planning.scenario.approve', 'planning.transfer.approve',\n"
    "           'planning.fasttrack.approve', 'resource.calendar.approve', 'resource.skill.approve',\n"
    "           'maintenance.machine.approve'"
)
V60_OWNER_BA = (
    V50_OWNER_BA + ",\n"
    "           'warehouse.snapshot.account', 'integration.import_profile.approve',\n"
    "           'integration.reconciliation.signoff', 'warehouse.count.approve', 'supply.requisition.approve'"
)

_v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
REVERSE_SQL: str = _v50.FORWARD_SQL  # the guard bodies as 0049 left them (byte-identical)
assert REVERSE_SQL.count(V50_OWNER_BA) == 3
FORWARD_SQL = (
    REVERSE_SQL.replace(V50_OWNER_BA, V60_OWNER_BA)
    .replace(
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 + DEC-074 + DEC-084 (matrix v5.0): owner_admin holds exactly these 26",
        "-- DEC-003; explicit exception DEC-056 + DEC-057 + DEC-062 + DEC-074 + DEC-084 + DEC-094 (matrix v6.0): owner_admin holds exactly these 31",
    )
    .replace(
        "seven PHASE_03 engineering, six PHASE_04 and seven PHASE_05 decisions only).",
        "seven PHASE_03 engineering, six PHASE_04, seven PHASE_05 and five PHASE_06 decisions only).",
    )
)
assert FORWARD_SQL.count(V60_OWNER_BA) == 3
assert set(GRANTS) | set(WITHHELD) == set(MATRIX) == set(PERMISSIONS)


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
            "PHASE06_MATRIX_ROLLBACK_REFUSED: users hold the matrix v6.0 role(s) "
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
        ("platform_core", "0053_phase06_rollback_guard"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),
    ]
