"""PHASE_10: permission matrix v10.0 - the PHASE_10 permissions and roles (P10-D1 option (a), PROVISIONAL by the
DEC-068 default of 2026-12-23 02:35 UTC; docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md). A later answer of the
employer wins and is a new matrix version, never an edit. Reversible, additive seed. Table and reasons:
docs/security/PHASE_10_PERMISSION_MATRIX.md.

TEMPORARY NUMBER, see 1001. When it is renumbered behind a matrix of PHASE_07 .. 09, ``PREVIOUS_VERSIONS`` moves to
the versions of that matrix. ``decision_id`` is DEC-068 (the rule that applied the default): P10-D1 has no DEC number
yet, and the column takes nothing else.

* 29 permissions: every permission that ``docs/api/phase10-planned.yaml`` names, with its MFA flag. MFA + BA + SoD
  on what approves or issues; ``costing.estimate.review`` has SoD only (the contract asks no MFA there, and a business
  approval always has one: ``ck_permission_ba_is_sod_and_mfa``); MFA only on the reads of pay and on the labour
  rate run. ``costing.quote.manage`` covers drafting and reviewing in the contract: the engine refuses the author.
* Four new BUSINESS roles: ``cost_officer``, ``finance_manager``, ``hr_officer``, ``hr_manager``. **No user is assigned
  (DEC-003)**; who holds a role is asked separately.
* Six existing roles gain cells and move to 10.0. ``owner_admin`` gets ``hr.payroll.read`` (answer of the employer,
  DEC-022: the owner sees pay, Finance does not) and the metrics. It gets no business approval, so the guard list
  of 0060 (32 pairs) stays as it is.
* **Withheld** (``WITHHELD``): in the catalogue, granted to nobody, because the person or the rule behind them is open.
* Pay: ``hr.payroll*`` only for the two HR roles and, read only, the owner. Never for Finance, Commercial, Supply,
  production, ``it_ops``, ``security_auditor`` or ``management_viewer``.

Same owner-only bypass as 0054 for the ACTIVE roles. Reverse: **refused** (``PHASE10_MATRIX_ROLLBACK_REFUSED``) while a
user holds one of the four new roles; otherwise everything is removed and the six roles get their version back.
Frozen data: no application code is imported.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "10.0"
DECISION = "DEC-068"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
VIEWER = "management_viewer"
CO = "commercial_officer"
CM = "commercial_manager"
SUPO = "supply_officer"
SUPM = "supply_manager"
# role -> matrix version before v10.0 (0022 / 0054 / 0060)
PREVIOUS_VERSIONS: dict[str, str] = {
    OWNER: "6.1",
    VIEWER: "6.0",
    CO: "2.0",
    CM: "6.0",
    SUPO: "6.0",
    SUPM: "6.0",
}

# code -> name_fa (all BUSINESS)
ROLES: dict[str, str] = {
    "cost_officer": "کارشناس بهای تمام‌شده",
    "finance_manager": "مدیر مالی",
    "hr_officer": "کارشناس منابع انسانی",
    "hr_manager": "مدیر منابع انسانی",
}
COST, FIN, HRO, HRM = ROLES

_FULL = (True, True, True)
_NONE = (False, False, False)
_MFA = (True, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "costing.rate.read": ("مشاهده کارت‌های نرخ و نسخه‌های آن", *_NONE),
    "costing.rate.propose": ("ساخت کارت نرخ و پیشنهاد نرخ", *_NONE),
    "costing.rate.approve": ("تأیید یا رد نرخ (نه پیشنهاددهنده)", *_FULL),
    "costing.material_price.read": ("مشاهده قیمت مواد", *_NONE),
    "costing.material_price.propose": ("پیشنهاد قیمت مواد", *_NONE),
    "costing.material_price.approve": ("تأیید یا رد قیمت مواد (نه پیشنهاددهنده)", *_FULL),
    "costing.estimate.read": ("مشاهده برآوردها (بدون بها و حاشیه)", *_NONE),
    "costing.estimate.manage": ("ساخت برآورد بهای تمام‌شده", *_NONE),
    "costing.estimate.review": ("بازبینی برآورد (نه سازنده)", False, False, True),
    "costing.breakdown.read": ("مشاهده ریز بهای تمام‌شده", *_NONE),
    "costing.margin.read": ("مشاهده بهای تمام‌شده و حاشیه سود", *_NONE),
    "costing.quote.read": ("مشاهده پیشنهادهای قیمت (بدون حاشیه)", *_NONE),
    "costing.quote.manage": ("تهیه و بازبینی پیشنهاد قیمت (بازبین غیر از تهیه‌کننده)", *_NONE),
    "costing.quote.issue": ("صدور یا پس گرفتن پیشنهاد قیمت (صادرکننده غیر از تهیه‌کننده)", *_FULL),
    "hr.skill.read": ("مشاهده سطح مهارت، گواهی و آموزش", *_NONE),
    "hr.skill.manage": ("پیشنهاد سطح مهارت و ثبت گواهی و آموزش", *_NONE),
    "hr.skill.approve": ("تأیید سطح مهارت و ابطال گواهی (نه پیشنهاددهنده)", *_FULL),
    "hr.performance.read": ("مشاهده عملکرد افراد", *_NONE),
    "hr.labour_rate.run": ("محاسبه نرخ دستمزد گروه مهارتی", *_MFA),
    "hr.payroll.read": ("مشاهده حقوق افراد (هر مشاهده ثبت می‌شود)", *_MFA),
    "hr.payroll_request.read": ("مشاهده درخواست‌های تغییر حقوق", *_MFA),
    "hr.payroll_request.create": ("ثبت، ارسال یا انصراف از درخواست تغییر حقوق", *_NONE),
    "hr.payroll_request.decide": ("تصمیم درباره درخواست تغییر حقوق (همراه با مجوز مرحله)", *_FULL),
    "hr.payroll_performance.decide": ("تصمیم مرحله بررسی عملکرد", *_FULL),
    "hr.payroll_hr.decide": ("تصمیم مرحله منابع انسانی", *_FULL),
    "hr.payroll_management.decide": ("تصمیم مرحله تأیید مدیریت", *_FULL),
    "analytics.metric.read": ("مشاهده شاخص و منشأ داده آن", *_NONE),
    "analytics.metric.manage": ("پیشنهاد تعریف شاخص", *_NONE),
    "analytics.metric.approve": (
        "تأیید، انتشار یا کنار گذاشتن شاخص (تأییدکننده غیر از پیشنهاددهنده)",
        *_FULL,
    ),
}

# permission -> why nobody holds it yet; granted by a later matrix version
WITHHELD: dict[str, str] = {
    "hr.labour_rate.run": "runs are closed (REV-1081; minutes basis of P10-D9)",
    "hr.payroll_performance.decide": "the approver is not named (DEC-022)",
    "hr.payroll_management.decide": "the approver is not named (DEC-022)",
    "hr.performance.read": "P10-D5 is open and the operation waits for PHASE_07",
    "analytics.metric.manage": "nobody is named (P10-D7)",
    "analytics.metric.approve": "nobody is named (P10-D7)",
}

# action -> role codes
GRANTS: dict[str, tuple[str, ...]] = {
    "costing.rate.read": (COST, FIN),
    "costing.rate.propose": (COST,),
    "costing.rate.approve": (FIN,),
    "costing.material_price.read": (COST, FIN, SUPO, SUPM),
    "costing.material_price.propose": (SUPO,),
    "costing.material_price.approve": (SUPM,),
    "costing.estimate.read": (COST, FIN, CO, CM),
    "costing.estimate.manage": (COST,),
    "costing.estimate.review": (FIN,),
    "costing.breakdown.read": (COST, FIN),
    "costing.margin.read": (COST, FIN, CM),
    "costing.quote.read": (CO, CM),
    "costing.quote.manage": (CO, CM),
    "costing.quote.issue": (CM,),
    "hr.skill.read": (HRO, HRM),
    "hr.skill.manage": (HRO,),
    "hr.skill.approve": (HRM,),
    "hr.payroll.read": (OWNER, HRO, HRM),
    "hr.payroll_request.read": (HRO, HRM),
    "hr.payroll_request.create": (HRO,),
    "hr.payroll_request.decide": (HRM,),
    "hr.payroll_hr.decide": (HRM,),
    "analytics.metric.read": (OWNER, VIEWER),
}
assert set(GRANTS) | set(WITHHELD) == set(PERMISSIONS) and not set(GRANTS) & set(WITHHELD)


def _known(apps: Any, db: str) -> bool:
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
    if not _known(apps, db):  # earlier catalogue not seeded (keeps the migration total)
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
            "PHASE10_MATRIX_ROLLBACK_REFUSED: users hold the matrix v10.0 role(s) "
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
    if _known(apps, db):
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        for code, version in PREVIOUS_VERSIONS.items():
            role.objects.using(db).filter(code=code).update(matrix_version=version)
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
    schema_editor.execute("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1003_phase10_rollback_guard"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
