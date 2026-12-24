"""PHASE_08 (WORK-AHEAD), part d: permission matrix of the ROUTED quality operations, reversible and additive.
Temporary number, see ``0800_phase08_quality_core``.

Source: DEC-143 (= N8-1 (a)), APPROVED by the employer (card, 2026-12-23 06:06 UTC): material inspectors and product inspectors
inspect, the quality manager decides, nobody decides on his own inspection. DEC-019 Q6 (card, 04:34 UTC): a permit
for a lower grade is approved by the quality manager and the commercial manager. Handoff ROLE_PERMISSION_MATRIX: QA /
QC row, "Production Operator: C defect report". A cell that neither settles has the narrower right; the list is in
docs/discovery/PHASE_08_DISCOVERY.md section 10.

* 28 permissions ``quality.*`` = exactly the ``x-aleekhan-permission`` values of the routed operations of
  docs/api/planned/phase-08.yaml. MFA as in the contract; every MFA row is a business approval with maker != checker
  (``ck_permission_ba_is_sod_and_mfa``, DEC-032). ``LATER`` lists the permissions of operations that are not routed;
  they are NOT seeded.
* New BUSINESS roles ``qc_inspector`` (products) and ``quality_manager``. ``qa_inspector`` stays the inspector
  of materials. No user is assigned (DEC-003).
* **No role both prepares and decides**: inspectors draft and record, the quality manager decides.
* ``owner_admin`` reads, as in the earlier matrices, and decides nothing (DEC-003): the exception list of
  ``ck_role_technical_no_business_approval`` is not touched. ``commercial_manager`` approves permits.
  ``operator_terminal`` reports defects and reads only his own reports (grant mode OWN).
* ``EXTRA_GRANTS``: existing permissions for further roles: the quality manager reads stock and holds, because he
  decides on them, and work batches: PHASE_07 refuses the disposition of a batch that its caller may not read
  (``production/interfaces.py``). ``qa_inspector`` has that right since 7.0; ``qc_inspector`` has none. **No right on the documents module** (REV-1280): S2 there includes prices and supplier terms.
  Whoever may read a case or a permit opens the files of that record through the quality API
  (``quality/services/files.py``: only files of the record, at most S2, audited).
* **Material (request of PHASE_06, follows from DEC-143):** ``qa.material_grade.set`` moves from ``qa_inspector`` to
  ``quality_manager``. ``qa.material_hold.release`` goes to ``quality_manager`` and to nobody else (REV-1286; 0060
  left it to this matrix, DEC-015 is APPROVED). Whoever applied a hold still does not release it
  (``warehouse/holds.py``). ``qa_inspector`` still inspects and applies holds; its other 6.0 and 7.0 grants stay.
* The rule gates stay as they are; a grant opens none of them.

ACTIVE roles are frozen: the schema owner disables the guard trigger inside the migration transaction as 0054 does;
the runtime role cannot (roles_check.sh).

Reverse: **refused** (``PHASE08_MATRIX_ROLLBACK_REFUSED``) while one of the two new roles has an assignment, also
an ended one (PROTECT, evidence); otherwise it removes the grants, the two roles and the permissions and restores the
previous versions. Frozen data: no application
code is imported.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "8.0"
DECISION = "DEC-143"
SEED = "MIGRATION_SEED"
OWNER = "owner_admin"
QAI = "qa_inspector"
CM = "commercial_manager"
OPERATOR = "operator_terminal"
# role -> matrix version before this one
PREVIOUS_VERSIONS: dict[str, str] = {OWNER: "6.1", QAI: "7.0", CM: "6.0", OPERATOR: "7.0"}

# code -> name_fa (all BUSINESS)
ROLES: dict[str, str] = {
    "qc_inspector": "بازرس محصول",
    "quality_manager": "مدیر کیفیت",
}
QCI, QM = ROLES

_FULL = (True, True, True)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "quality.grade.read": ("مشاهده کدهای گرید", *_NONE),
    "quality.grade.manage": ("پیشنهاد کد گرید", *_NONE),
    "quality.grade.approve": ("تأیید یا بازنشسته‌کردن کد گرید (نه پیشنهاددهنده)", *_FULL),
    "quality.spec.read": ("مشاهده استانداردهای کیفیت", *_NONE),
    "quality.spec.manage": ("ساخت و ارسال پیش‌نویس استاندارد کیفیت", *_NONE),
    "quality.spec.approve": ("تأیید، رد یا پایان استاندارد کیفیت (نه نویسنده)", *_FULL),
    "quality.sample_plan.read": ("مشاهده طرح‌های نمونه‌برداری", *_NONE),
    "quality.sample_plan.manage": ("ساخت و ارسال پیش‌نویس طرح نمونه‌برداری", *_NONE),
    "quality.sample_plan.approve": ("تأیید یا رد طرح نمونه‌برداری (نه نویسنده)", *_FULL),
    "quality.defect.read": ("مشاهده کدهای عیب", *_NONE),
    "quality.defect.manage": ("پیشنهاد و ویرایش کد عیب", *_NONE),
    "quality.defect.approve": ("تأیید یا بازنشسته‌کردن کد عیب (نه پیشنهاددهنده)", *_FULL),
    "quality.defect_report.read": ("مشاهده گزارش‌های عیب", *_NONE),
    "quality.defect_report.create": ("ثبت گزارش عیب", *_NONE),
    "quality.defect_report.triage": ("رسیدگی به گزارش عیب", *_NONE),
    "quality.ncr.read": ("مشاهده پرونده‌های عدم انطباق و اقدامات", *_NONE),
    "quality.ncr.create": ("باز کردن پرونده عدم انطباق", *_NONE),
    "quality.ncr.manage": ("مهار، ریشه‌یابی و ویرایش پرونده", *_NONE),
    "quality.ncr.approve_action": ("تأیید برنامه اقدام یا لغو اقدام تأییدشده", *_FULL),
    "quality.ncr.verify": ("راستی‌آزمایی پرونده", *_FULL),
    "quality.ncr.close": ("بستن پرونده", *_FULL),
    "quality.capa.manage": ("برنامه‌ریزی، ویرایش یا لغو اقدام", *_NONE),
    "quality.capa.complete": ("ثبت انجام اقدامِ خود", *_NONE),
    "quality.capa.verify_effectiveness": ("بررسی اثربخشی اقدام (نه مسئول اقدام)", *_FULL),
    "quality.deviation.read": ("مشاهده مجوزهای انحراف", *_NONE),
    "quality.deviation.request": ("ساخت و ارسال درخواست مجوز انحراف", *_NONE),
    "quality.deviation.approve": ("تأیید یا رد مجوز انحراف در سمت خود (نه درخواست‌کننده)", *_FULL),
    "quality.deviation.revoke": ("لغو مجوز انحراف", *_FULL),
}

# action -> role codes (columns OA, QAI, QCI, QM, CM, operator)
MATRIX: dict[str, tuple[str, ...]] = {
    "quality.grade.read": (OWNER, QAI, QCI, QM, CM),
    "quality.grade.manage": (QAI,),
    "quality.grade.approve": (QM,),
    "quality.spec.read": (OWNER, QAI, QCI, QM),
    "quality.spec.manage": (QAI,),
    "quality.spec.approve": (QM,),
    "quality.sample_plan.read": (OWNER, QAI, QCI, QM),
    "quality.sample_plan.manage": (QAI,),
    "quality.sample_plan.approve": (QM,),
    "quality.defect.read": (OWNER, QAI, QCI, QM),
    "quality.defect.manage": (QAI, QCI),
    "quality.defect.approve": (QM,),
    "quality.defect_report.read": (OWNER, QAI, QCI, QM, OPERATOR),
    "quality.defect_report.create": (QAI, QCI, OPERATOR),
    "quality.defect_report.triage": (QM,),
    "quality.ncr.read": (OWNER, QAI, QCI, QM),
    "quality.ncr.create": (QAI, QCI),
    "quality.ncr.manage": (QAI, QCI),
    "quality.ncr.approve_action": (QM,),
    "quality.ncr.verify": (QM,),
    "quality.ncr.close": (QM,),
    "quality.capa.manage": (QAI, QCI),
    "quality.capa.complete": (QAI, QCI),
    "quality.capa.verify_effectiveness": (QM,),
    "quality.deviation.read": (OWNER, QCI, QM, CM),
    "quality.deviation.request": (QCI,),
    "quality.deviation.approve": (QM, CM),
    "quality.deviation.revoke": (QM,),
}
GRANTS = MATRIX  # nothing is withheld: what has no routed operation is not seeded at all (``LATER``)
# cells with the grant mode OWN (own records only); every other cell is SCOPE
OWN_CELLS: frozenset[tuple[str, str]] = frozenset(
    {
        ("quality.defect_report.read", OPERATOR),
        ("quality.defect_report.create", OPERATOR),
        ("quality.capa.complete", QAI),
        ("quality.capa.complete", QCI),
    }
)
# permissions whose operations are not routed yet: not seeded, granted by the matrix version of their step
LATER: tuple[str, ...] = (
    "quality.actual_grade.propose",
    "quality.incoming_inspection.decide",
    "quality.inspection.read",
    "quality.inspection.record",
    "quality.product_hold.apply",
    "quality.product_hold.read",
    "quality.product_hold.release",
    "quality.qc_disposition.decide",
    "quality.qc_disposition.reverse",
    "quality.release_record.correct",
    "quality.release_record.withdraw",
    "quality.release_status.read",
    "quality.summary.read",
)
# existing permissions given to further roles: (role, permission) -> sensitivity cap; removed again by the reverse
EXTRA_GRANTS: dict[tuple[str, str], str] = {
    (QM, "warehouse.stock.read"): "",
    (QM, "qa.material_hold.read"): "",
    (QM, "qa.material_grade.set"): "",
    (QM, "qa.material_hold.release"): "",
    (QM, "production.batch.read"): "",
}
# taken away here and given back by the reverse
TAKEN: tuple[tuple[str, str], ...] = ((QAI, "qa.material_grade.set"),)
assert set(MATRIX) == set(PERMISSIONS) and not set(LATER) & set(PERMISSIONS)
assert all(role in MATRIX[action] for action, role in OWN_CELLS)


def grant_mode(action: str, code: str) -> str:
    return "OWN" if (action, code) in OWN_CELLS else "SCOPE"


def _earlier_roles(apps: Any, db: str) -> bool:
    found = apps.get_model("platform_core", "Role").objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS))
    return bool(found.count() == len(PREVIOUS_VERSIONS))


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    permission = apps.get_model("platform_core", "Permission").objects.using(db)
    known = set(permission.filter(action__in=[a for _r, a in EXTRA_GRANTS]).values_list("action", flat=True))
    role = apps.get_model("platform_core", "Role").objects.using(db)
    grant = apps.get_model("platform_core", "RolePermission").objects.using(db)
    for action, (desc, mfa, ba, sod) in PERMISSIONS.items():
        permission.create(
            action=action,
            module="quality",
            description_fa=desc,
            sensitivity="",
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=DECISION,
        )
    for code, name in ROLES.items():
        role.create(
            code=code, name_fa=name, kind="BUSINESS", status="DRAFT", decision_id=DECISION, provenance=SEED
        )

    def give(codes: Any) -> None:
        cells = [(a, c, "") for a, holders in MATRIX.items() for c in holders]
        cells += [(a, c, cap) for (c, a), cap in EXTRA_GRANTS.items() if a in known]
        for action, code, cap in cells:
            if code in codes:
                grant.create(
                    role=role.get(code=code),
                    permission_id=action,
                    grant_mode=grant_mode(action, code),
                    max_sensitivity=cap,
                )

    give(ROLES)
    role.filter(code__in=list(ROLES)).update(status="ACTIVE", matrix_version=MATRIX_VERSION)
    if not _earlier_roles(apps, db):  # earlier catalogue not seeded (keeps the migration total)
        return
    # existing ACTIVE roles: owner-only bypass of the frozen-grant guard, inside this transaction
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    give(PREVIOUS_VERSIONS)
    for code, action in TAKEN:
        grant.filter(role__code=code, permission_id=action).delete()
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.filter(code__in=list(PREVIOUS_VERSIONS)).update(matrix_version=MATRIX_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def unseed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT r.code FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE r.code = ANY(%s) GROUP BY r.code ORDER BY r.code",
            [list(ROLES)],
        )
        assigned = [row[0] for row in cur.fetchall()]
    if assigned:
        raise RuntimeError(
            "PHASE08_MATRIX_ROLLBACK_REFUSED: users hold or held the quality role(s) "
            + ", ".join(assigned)
            + " (an assignment, also an ended one, is evidence and is never removed silently)"
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role_permission WHERE permission_action = ANY(%s)", [list(PERMISSIONS)]
    )
    for code, action in EXTRA_GRANTS:
        schema_editor.execute(
            "DELETE FROM platform_role_permission WHERE permission_action = %s AND role_id IN "
            "(SELECT id FROM platform_role WHERE code = %s)",
            [action, code],
        )
    for code, action in TAKEN:
        schema_editor.execute(
            "INSERT INTO platform_role_permission (role_id, permission_action, grant_mode, max_sensitivity) "
            "SELECT r.id, p.action, 'SCOPE', '' FROM platform_role r, platform_permission p "
            "WHERE r.code = %s AND p.action = %s",
            [code, action],
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    # raw DELETE: the ORM collector of the historical models cannot follow the reverse relations here
    schema_editor.execute(
        "DELETE FROM platform_role WHERE code = ANY(%s) AND provenance = %s", [list(ROLES), SEED]
    )
    if _earlier_roles(apps, db):
        role = apps.get_model("platform_core", "Role").objects.using(db)
        schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        for code, version in PREVIOUS_VERSIONS.items():
            role.filter(code=code).update(matrix_version=version)
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
    schema_editor.execute("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0802_phase08_rollback_guard"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
