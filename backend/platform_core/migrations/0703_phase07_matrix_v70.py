"""DEC-112 (= N7-1 (a)), APPROVED by the employer 2026-12-22 19:55 UTC
(control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md):
permission matrix v7.0 - the PHASE_07 permissions (reversible, additive). Source: docs/discovery/PHASE_07_DISCOVERY.md
section 9, cell by cell. A later answer is a new matrix version, never an edit.

THE NUMBERS 0700 - 0703 ARE TEMPORARY (see ``phase07_schema``): renumbering = rename + ``dependencies``.

* One new role, ``hall_display`` (DEC-121, employer 2026-12-24 08:28:33 UTC): the account of the hall screen holds it and
  nothing else, and it holds ``production.public_board.read`` and nothing else (guards in ``phase07_db_guards``). No user
  assigned (DEC-003). ``owner_admin`` gets nothing: section 9 gives him no cell, so the guard
  functions stay as 0060 left them, 0061 to 0064 did not touch them (32 pairs).
* Built on v6.4 (0064, DEC-011 item 6) over v6.3 (0062, DEC-011) and v6.2 (0061, DEC-017 (b), DEC-098 (a)): this file only adds grants of its own permissions, so
  every grant of v6.1 to v6.4 stays (the publication of a time standard with planning and the style time groups too). The
  reverse puts the two warehouse roles back on 6.2, ``production_manager`` and ``planning_manager`` on 6.4. The two
  engineering roles get nothing here and stay on 6.4.
* ``own`` cells of the operator are grant mode OWN; all others SCOPE (the own line is the record scope of 07.4).
* BA permissions are maker != checker with fresh MFA; ``production.terminal_device.manage`` needs MFA only.
* ``WITHHELD``: permissions whose every planned operation waits for an undecided item exist without a grant. A
  granted permission may still have waiting operations: the service refuses those (``RULE_NOT_APPROVED``). DEC-113 (N7-2,
  credit), DEC-114 (N7-3, two lines) and DEC-115 (N7-4, replacement of scrap) are APPROVED (a) since 2026-12-23 04:32 UTC,
  therefore ``production.shift_target.manage``, ``production.line_split.*`` and ``production.replacement.request`` are granted.
  DEC-117 (N7-6, correcting a wrong entry) is APPROVED (a) since 2026-12-23 06:06 UTC, therefore ``production.ledger.reverse``
  is granted; until when each holder may use it is checked by the service.
  DEC-118 (N7-7, handover) is APPROVED (a) since 2026-12-23 06:31 UTC; it withheld nothing: ``production.shift.manage`` was
  granted before because ``openShift`` did not wait for it.
  DEC-119 (N7-8, stops) is APPROVED (a) since 2026-12-23 10:34 UTC, therefore ``production.reason_code.approve`` is granted.
  DEC-120 (N7-9, figures of one person) is APPROVED (c) since 2026-12-23 11:29 UTC, therefore ``production.performance.read``
  is granted, and to ``management_viewer`` too.
  DEC-124 (N7-13, repair orders and calibration) is APPROVED (a) since 2026-12-24 04:36 UTC, therefore
  ``maintenance.order.manage`` and ``maintenance.instrument.manage`` are granted, to ``maintenance_officer`` only.
  DEC-122 (N7-11, material on the floor) is APPROVED (a) since 2026-12-24 06:54 UTC; its operations wait no more since
  PHASE_06 was accepted, therefore ``production.material.consume`` is granted.

Reverse: removes grants, permissions and the new role and puts each other role back to its earlier version. Refused
(``PHASE07_MATRIX_ROLLBACK_REFUSED``) while an account of a hall screen exists or anybody ever held the role: an account
is never deleted, and its kind is unknown to the schema before 0700. Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "7.0"
DECISION = "DEC-112"
DISPLAY_DECISION = "DEC-121"

OPT = "operator_terminal"
LSUP = "line_supervisor"
PM = "production_manager"
PLM = "planning_manager"
PO = "planning_officer"
MNT = "maintenance_officer"
WHO = "warehouse_officer"
WHM = "warehouse_manager"
QA = "qa_inspector"
MV = "management_viewer"
IT = "it_ops"
DSP = "hall_display"  # new
WH = (WHO, WHM)
OWN = "OWN"
SCOPE = "SCOPE"
# role -> matrix version before v7.0
PREVIOUS_VERSIONS: dict[str, str] = {
    OPT: "1.0",
    LSUP: "5.0",
    PM: "6.4",  # 0064
    PLM: "6.4",
    PO: "6.0",
    MNT: "5.0",
    WHO: "6.2",  # 0061
    WHM: "6.2",
    QA: "6.0",
    MV: "6.0",
    IT: "1.0",
}
ROLES: dict[str, str] = {DSP: "نمایشگر تابلوی سالن"}  # TECHNICAL: a device, never a business approval
SEED = "MIGRATION_SEED"

_BA = (True, True, True)
_MFA = (True, False, False)
_NONE = (False, False, False)
# action -> (description_fa, mfa_step_up, business_approval, maker_checker)
PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "production.order.read": ("مشاهده دستور کار و پیشرفت آن", *_NONE),
    "production.order.manage": ("ساخت، توقف، ادامه و بستن دستور کار", *_NONE),
    "production.order.release": ("آزادسازی دستور کار", *_NONE),
    "production.order.cancel": ("لغو دستور کار آزادشده (نه آزادکننده)", *_BA),
    "production.batch.read": ("مشاهده دسته، عملیات، باندل، شجره و تابلوی خط", *_NONE),
    "production.batch.manage": ("ساخت، تقسیم، ادغام، تعیین خط و مسیر دسته", *_NONE),
    "production.line_split.request": ("درخواست کار هم‌زمان در دو خط", *_NONE),
    "production.line_split.approve": ("تأیید یا رد کار در دو خط (نه درخواست‌کننده)", *_BA),
    "production.label.issue": ("چاپ برچسب باندل", *_NONE),
    "production.ledger.read": ("مشاهده دفتر تعداد تولید", *_NONE),
    "production.ledger.reverse": ("برگرداندن ثبت اشتباه تولید", *_NONE),
    "production.activity.read": ("مشاهده کارهای جاری و کارهای من", *_NONE),
    "production.activity.record": ("شروع، توقف، پایان کار و ثبت تعداد", *_NONE),
    "production.qc.submit": ("تحویل کار به کنترل کیفیت", *_NONE),
    "production.qc.read": ("مشاهده تحویل‌ها به کنترل کیفیت", *_NONE),
    "production.rework.read": ("مشاهده دوباره‌کاری و درخواست جایگزین", *_NONE),
    "production.rework.manage": ("برنامه و پایان دوباره‌کاری", *_NONE),
    "production.replacement.request": ("درخواست تولید جایگزین ضایعات", *_NONE),
    "production.replacement.approve": ("تأیید، رد یا پس‌گرفتن جایگزین (نه درخواست‌کننده)", *_BA),
    "production.material.read": ("مشاهده تحویل مواد به تولید و برگشت آن", *_NONE),
    "production.material.accept": ("پذیرش مواد حواله‌شده و درخواست برگشت", *_NONE),
    "production.material.consume": ("ثبت مصرف مواد", *_NONE),
    "production.transfer.propose": ("تحویل دسته به خط دیگر", *_NONE),
    "production.transfer.receive": ("شمارش و پذیرش دسته از خط دیگر (نه تحویل‌دهنده)", *_NONE),
    "production.shift.read": ("مشاهده شیفت و تحویل شیفت", *_NONE),
    "production.shift.manage": ("باز کردن شیفت، حضور و تحویل شیفت", *_NONE),
    "production.shift_target.manage": ("تغییر هدف شیفت", *_NONE),
    "production.performance.read": ("مشاهده کارکرد نفر", *_NONE),
    "production.downtime.read": ("مشاهده توقف‌های خط", *_NONE),
    "production.downtime.record": ("ثبت و پایان توقف خط", *_NONE),
    "production.reason_code.read": ("مشاهده کدهای علت", *_NONE),
    "production.reason_code.manage": ("پیشنهاد و کنار گذاشتن کد علت", *_NONE),
    "production.reason_code.approve": ("تأیید کد علت (نه پیشنهاددهنده)", *_BA),
    "production.station.read": ("مشاهده ایستگاه‌ها", *_NONE),
    "production.station.manage": ("تعریف و تغییر ایستگاه", *_NONE),
    "production.terminal_device.read": ("مشاهده دستگاه‌های خط", *_NONE),
    "production.terminal_device.manage": ("ثبت و ابطال دستگاه خط", *_MFA),
    "production.offline_conflict.read": ("مشاهده ثبت‌های آفلاین در انتظار تصمیم", *_NONE),
    "production.offline_conflict.resolve": ("تعیین تکلیف ثبت آفلاین (نه ثبت‌کننده)", *_NONE),
    "production.public_board.read": ("مشاهده تابلوی عمومی خط", *_NONE),
    "maintenance.order.read": ("مشاهده دستور تعمیر و سرویس", *_NONE),
    "maintenance.order.manage": ("باز کردن، تکمیل و لغو دستور تعمیر", *_NONE),
    "maintenance.instrument.read": ("مشاهده ابزار اندازه‌گیری و اعتبار آن", *_NONE),
    "maintenance.instrument.manage": ("ثبت ابزار اندازه‌گیری و کالیبراسیون", *_NONE),
}

# action -> role codes, section 9 cell by cell
MATRIX: dict[str, tuple[str, ...]] = {
    "production.order.read": (LSUP, PM, PLM, PO, MV),
    "production.order.manage": (PO, PM),
    "production.order.release": (PM,),
    "production.order.cancel": (PM,),
    "production.batch.read": (LSUP, PM, PLM, PO, QA, *WH, MV),
    "production.batch.manage": (LSUP, PM),
    "production.line_split.request": (LSUP, PO, PM),
    "production.line_split.approve": (PLM,),
    "production.label.issue": (LSUP,),
    "production.ledger.read": (LSUP, PM, QA),
    "production.ledger.reverse": (OPT, LSUP, PM),
    "production.activity.read": (OPT, LSUP, PM),
    "production.activity.record": (OPT, LSUP),
    "production.qc.submit": (LSUP,),
    "production.qc.read": (LSUP, PM, QA),
    "production.rework.read": (LSUP, PM, QA),
    "production.rework.manage": (LSUP, PM),
    "production.replacement.request": (LSUP,),
    "production.replacement.approve": (PM,),
    "production.material.read": (LSUP, PM, *WH),
    "production.material.accept": (LSUP,),
    "production.material.consume": (LSUP,),
    "production.transfer.propose": (LSUP,),
    "production.transfer.receive": (LSUP,),
    "production.shift.read": (LSUP, PM, PLM),
    "production.shift.manage": (LSUP, PM),
    "production.shift_target.manage": (PM,),
    "production.performance.read": (OPT, LSUP, PM, MV),  # management: DEC-120 (c)
    "production.downtime.read": (LSUP, PM, PLM, MNT),
    "production.downtime.record": (LSUP, PM),
    "production.reason_code.read": (OPT, LSUP, PM, MNT, QA),
    "production.reason_code.manage": (LSUP, PM),
    "production.reason_code.approve": (PM,),
    "production.station.read": (OPT, LSUP, PM, PO),
    "production.station.manage": (PM,),
    "production.terminal_device.read": (LSUP, PM, IT),
    "production.terminal_device.manage": (IT,),
    "production.offline_conflict.read": (OPT, LSUP, PM),
    "production.offline_conflict.resolve": (LSUP, PM),
    "production.public_board.read": (DSP, PM, LSUP),  # DEC-121 (a)
    "maintenance.order.read": (MNT, PM, LSUP),
    "maintenance.order.manage": (MNT,),
    "maintenance.instrument.read": (MNT, QA, PM),
    "maintenance.instrument.manage": (MNT,),
}
OWN_CELLS = {
    ("production.ledger.reverse", OPT),
    ("production.activity.read", OPT),
    ("production.activity.record", OPT),
    ("production.performance.read", OPT),
    ("production.offline_conflict.read", OPT),
}

SENSITIVITY = {"production.performance.read": "S3"}  # working times of a person

# permission -> the undecided items on EVERY one of its planned operations
WITHHELD: dict[str, tuple[str, ...]] = {
    "production.order.cancel": ("DEC-123",),
    "production.label.issue": ("DEC-018",),
    "production.terminal_device.manage": ("DEC-018",),
    "production.offline_conflict.resolve": ("DEC-018",),
}
GRANTS: dict[str, tuple[str, ...]] = {a: codes for a, codes in MATRIX.items() if a not in WITHHELD}
assert set(MATRIX) == set(PERMISSIONS)


def grant_mode(action: str, code: str) -> str:
    return OWN if (action, code) in OWN_CELLS else SCOPE


def _set_versions(apps: Any, schema_editor: Any, versions: dict[str, str]) -> None:
    """``matrix_version`` of an ACTIVE role is frozen: owner-only bypass inside this transaction (as 0054)."""
    role = apps.get_model("platform_core", "Role").objects.using(schema_editor.connection.alias)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        role.filter(code=code).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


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
            sensitivity=SENSITIVITY.get(action, ""),
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=DECISION,
        )
    for code, name in ROLES.items():
        new = role.objects.using(db).create(
            code=code,
            name_fa=name,
            kind="TECHNICAL",
            status="DRAFT",
            decision_id=DISPLAY_DECISION,
            provenance=SEED,
        )
        for action, codes in GRANTS.items():
            if code in codes:
                role_permission.objects.using(db).create(
                    role=new, permission_id=action, grant_mode=SCOPE, max_sensitivity=""
                )
        role.objects.using(db).filter(pk=new.pk).update(status="ACTIVE", matrix_version=MATRIX_VERSION)
    roles = {r.code: r for r in role.objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS))}
    if len(roles) != len(PREVIOUS_VERSIONS):  # earlier catalogue not seeded (keeps the migration total)
        return
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in GRANTS.items():
        for code in codes:
            if code in ROLES:
                continue
            role_permission.objects.using(db).create(
                role=roles[code],
                permission_id=action,
                grant_mode=grant_mode(action, code),
                max_sensitivity="",
            )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, dict.fromkeys(PREVIOUS_VERSIONS, MATRIX_VERSION))


def refuse_while_a_screen_exists(schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT (SELECT count(*) FROM platform_user WHERE account_kind = 'DISPLAY'), "
            "(SELECT count(*) FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
            "WHERE r.code = ANY(%s))",
            [list(ROLES)],
        )
        accounts, assigned = cur.fetchone()
    if accounts or assigned:
        raise RuntimeError(
            f"PHASE07_MATRIX_ROLLBACK_REFUSED: {accounts} account(s) of a hall screen and {assigned} assignment(s) of "
            "its role exist (an account is disabled, never deleted)"
        )


def unseed(apps: Any, schema_editor: Any) -> None:
    refuse_while_a_screen_exists(schema_editor)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role_permission WHERE permission_action = ANY(%s)", [list(PERMISSIONS)]
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role WHERE code = ANY(%s) AND provenance = %s", [list(ROLES), SEED]
    )
    _set_versions(apps, schema_editor, PREVIOUS_VERSIONS)
    schema_editor.execute("DELETE FROM platform_permission WHERE action = ANY(%s)", [list(PERMISSIONS)])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0702_phase07_rollback_guard"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
