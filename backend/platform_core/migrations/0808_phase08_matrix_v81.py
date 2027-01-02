"""PHASE_08 (WORK-AHEAD), part i: permission matrix 8.1 of inspection, decision, release and returns; reversible
and additive. Temporary number, see ``0800_phase08_quality_core``. **PHASE_09 depends on this migration.**

Source: DEC-143 (= N8-1 (a)), APPROVED by the employer (card, 2026-12-23 06:06 UTC): material inspectors and product
inspectors inspect, the quality manager decides, nobody decides on his own inspection. The cells that this
decision does not settle (who reads, who applies a hold, who hands blocked goods over) are **APPROVED by the employer
exactly as listed** (2026-12-30 16:14 UTC), docs/discovery/PHASE_08_INTEGRATION_NOTES.md section 42.
``decision_id`` of a row is DEC-143 only for the four permissions of ``SETTLED``; eight others carry DEC-166, the
number of that approval. ``quality.evidence.upload`` carries DEC-169 (APPROVED (a), employer card 2027-01-02 07:19
UTC): inspectors and the quality manager upload files themselves, only for their own quality records. Which record
that is says ``quality/services/uploads.py``; the right opens no document.

* The permissions that 0803 left out (``LATER``) because their operations were not routed; ``quality.summary.read``
  is still left out. MFA as in the contract; every MFA row is a business approval with maker != checker.
* ``quality.blocked_goods.hand_over``: PHASE_07 asks it when blocked goods go back to Production. It belongs to the
  hand-over in the warehouse and to the decision on a return, so the quality manager has it too.
* No role is new and no user is assigned (DEC-003). The rule gates stay as they are; a grant opens none of them.
* Forward **refused** (``PHASE08_MATRIX_VERSION_CONFLICT``) when a role is not at the version that this matrix
  builds on: a newer version of PHASE_06 or PHASE_07 is never overwritten.

Reverse: removes the grants and the permissions and gives every role its former version. Frozen data: no
application code is imported.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "8.1"
DECISION = "DEC-143"
LISTED = "DEC-166"  # APPROVED by the employer 2026-12-30 16:14 UTC, as listed in notes section 42
UPLOAD = "DEC-169"  # APPROVED (a), employer card 2027-01-02 07:19 UTC
OWNER = "owner_admin"
QAI = "qa_inspector"
QCI = "qc_inspector"
QM = "quality_manager"
CM = "commercial_manager"
WO = "warehouse_officer"
WM = "warehouse_manager"
ROLES: dict[str, str] = {}  # none is new
# role -> matrix version before this one; the two of 0803 exist in every catalogue, the others with the earlier ones
PREVIOUS_VERSIONS: dict[str, str] = {
    OWNER: "8.0",
    QAI: "8.0",
    CM: "8.0",
    WO: "7.0",
    WM: "7.0",
    QCI: "8.0",
    QM: "8.0",
}
OF_0803 = (QCI, QM)

_FULL = (True, True, True)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "quality.inspection.read": ("مشاهده بازرسی، گرید واقعی و تصمیم کیفیت", *_NONE),
    "quality.inspection.record": ("ثبت و ارسال بازرسی مواد و محصول", *_NONE),
    "quality.actual_grade.propose": ("پیشنهاد گرید واقعی محصول", *_NONE),
    "quality.incoming_inspection.decide": ("تصمیم درباره محموله مواد (نه بازرس)", *_FULL),
    "quality.qc_disposition.decide": ("تصمیم درباره محصول، برگشتی و کالای مسدود (نه بازرس)", *_FULL),
    "quality.qc_disposition.reverse": ("برگرداندن تصمیم کیفیت", *_FULL),
    "quality.release_status.read": ("مشاهده وضعیت و سوابق ترخیص", *_NONE),
    "quality.release_record.withdraw": ("پس‌گرفتن ترخیص", *_FULL),
    "quality.release_record.correct": ("اصلاح گرید یا تعداد ترخیص", *_FULL),
    "quality.product_hold.read": ("مشاهده توقف‌های محصول", *_NONE),
    "quality.product_hold.apply": ("توقف محصول ترخیص‌شده", *_NONE),
    "quality.product_hold.release": ("رفع توقف محصول (نه ثبت‌کننده)", *_FULL),
    "quality.blocked_goods.hand_over": ("تحویل کالای مسدود به تولید یا ضایعات", *_NONE),
    "quality.evidence.upload": ("بارگذاری عکس و مدرک، فقط برای پرونده کیفیت خود", *_NONE),
}

# what DEC-143 itself settles: who records and who decides
SETTLED: tuple[str, ...] = (
    "quality.inspection.record",
    "quality.incoming_inspection.decide",
    "quality.qc_disposition.decide",
    "quality.qc_disposition.reverse",
)
# action -> role codes
MATRIX: dict[str, tuple[str, ...]] = {
    "quality.inspection.read": (OWNER, QAI, QCI, QM),
    "quality.inspection.record": (QAI, QCI),
    "quality.actual_grade.propose": (QCI,),
    "quality.incoming_inspection.decide": (QM,),
    "quality.qc_disposition.decide": (QM,),
    "quality.qc_disposition.reverse": (QM,),
    "quality.release_status.read": (OWNER, QCI, QM, CM),
    "quality.release_record.withdraw": (QM,),
    "quality.release_record.correct": (QM,),
    "quality.product_hold.read": (OWNER, QCI, QM, CM),
    "quality.product_hold.apply": (QCI, QM),
    "quality.product_hold.release": (QM,),
    "quality.blocked_goods.hand_over": (WO, WM, QM),
    "quality.evidence.upload": (QAI, QCI, QM),
}
GRANTS = MATRIX
# no operation of the contract that is routed asks it: not seeded
LATER: tuple[str, ...] = ("quality.summary.read",)
assert set(MATRIX) == set(PERMISSIONS) and not set(LATER) & set(PERMISSIONS)
assert {c for codes in MATRIX.values() for c in codes} == set(PREVIOUS_VERSIONS)


def decision_of(action: str) -> str:
    if action == "quality.evidence.upload":
        return UPLOAD
    return DECISION if action in SETTLED else LISTED


def _roles(apps: Any, db: str) -> list[str]:
    """All seven, or only the two of 0803 when the earlier catalogue is not seeded (keeps the migration total)."""
    found = apps.get_model("platform_core", "Role").objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS))
    versions = dict(found.values_list("code", "matrix_version"))
    return list(PREVIOUS_VERSIONS) if len(versions) == len(PREVIOUS_VERSIONS) else list(OF_0803)


def _set_versions(apps: Any, schema_editor: Any, versions: dict[str, str]) -> None:
    role = apps.get_model("platform_core", "Role").objects.using(schema_editor.connection.alias)
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        role.filter(code=code).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    codes = _roles(apps, db)
    role = apps.get_model("platform_core", "Role").objects.using(db)
    ids = {}
    for code, pk, version in role.filter(code__in=codes).values_list("code", "pk", "matrix_version"):
        ids[code] = pk
        if version != PREVIOUS_VERSIONS[code]:
            raise RuntimeError(
                f"PHASE08_MATRIX_VERSION_CONFLICT: role {code} is at matrix {version}, expected "
                f"{PREVIOUS_VERSIONS[code]}; a later version of another phase is not overwritten"
            )
    permission = apps.get_model("platform_core", "Permission").objects.using(db)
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
            decision_id=decision_of(action),
        )
    grant = apps.get_model("platform_core", "RolePermission").objects.using(db)
    # ACTIVE roles: owner-only bypass of the frozen-grant guard, inside this transaction (as 0803)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, holders in MATRIX.items():
        for code in holders:
            if code in codes:
                grant.create(role_id=ids[code], permission_id=action, grant_mode="SCOPE", max_sensitivity="")
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, dict.fromkeys(codes, MATRIX_VERSION))


def unseed(apps: Any, schema_editor: Any) -> None:
    codes = _roles(apps, schema_editor.connection.alias)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role_permission WHERE permission_action = ANY(%s)", [list(PERMISSIONS)]
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])
    _set_versions(apps, schema_editor, {c: PREVIOUS_VERSIONS[c] for c in codes})


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0807_phase08_incoming_inspection"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
