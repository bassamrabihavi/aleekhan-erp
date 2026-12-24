"""Matrix v6.2 (PHASE_06 / 06.8 final wiring): DEC-017 (b) APPROVED by the employer (card 2026-12-24 04:35 UTC;
control/decisions/DECISION_LOG.md) - grant the matrix v6.0 permission that stayed withheld in v6.1 only because
DEC-017 was open, and split the GAP cancel off ``warehouse.gap.close`` for DEC-098 (a) (reversible, additive
seed). Source of the receipt grant: the section-14 cell already in ``0054.MATRIX`` (the catalogue row of 0054
keeps ``matrix_version`` 6.0 and ``decision_id`` DEC-094). No new role.

* ``warehouse.receipt.post`` -> ``warehouse_officer``, ``warehouse_manager`` (physical receipt; only Warehouse
  posts it, ``RECEIPT_NOT_BY_SUPPLY``). No MFA / business-approval flag (0054 row), so the owner guards of
  0054 / 0060 are untouched (owner_admin is not a holder; his 32 business-approval pairs stay 32).

**Still withheld** (``STILL_WITHHELD``; catalogue rows granted to nobody, 403 for every role):

* ``supply.requirement.run``: DEC-017 (b) and DEC-106 (a) are APPROVED and its rule gates are open, but its only
  operation ``startRequirementRun`` stays PLANNED in the contract (the input assembly from the database is not
  built; not routed). A grant without a served operation would be a permission for nothing; it is granted to its
  section-14 holders (supply_officer, planning_officer) by the step that implements the run.
* ``qa.material_hold.release``: per DEC-143 the quality manager decides on releases; the PHASE_08 thread grants it
  to its new ``quality_manager`` role (unchanged from v6.1).

**DEC-098 (a)** APPROVED (same card): "a GAP closes only by a warehouse receipt; the warehouse manager may cancel
it with a reason". The single v6.0 permission ``warehouse.gap.close`` (WHO, WHM; label "close or cancel") is
split:

* new catalogue row ``warehouse.gap.cancel`` (``NEW_PERMISSIONS``; label "لغو پرونده GAP", no MFA / BA flag,
  module ``warehouse``, ``matrix_version`` 6.2, ``decision_id`` DEC-098) granted to ``warehouse_manager`` only
  (``NEW_GRANTS``); the officer keeps closing (after receipts brought ``qty_open`` to 0) but never cancels;
* the label of ``warehouse.gap.close`` loses "یا لغو" (``RELABEL``: old -> new; the flags are untouched).

The two touched roles move to ``matrix_version`` 6.2 (``warehouse_officer``, ``warehouse_manager``; owner_admin
stays on 6.1, every other role keeps its version). Same owner-only bypass as 0054 / 0060 for the ACTIVE roles
(grants and ``matrix_version`` are frozen): the schema owner disables the guard trigger for the statements inside
this migration transaction; the runtime DB role cannot (ops/db/roles_check.sh). No user is assigned (DEC-003).

Reverse: removes exactly the two receipt grants, the cancel grant and the ``warehouse.gap.cancel`` row, restores
the v6.0 label of ``warehouse.gap.close`` and puts the two roles back on 6.1 (no SQL guard body changes, so the
schema diff after a round trip is empty). Like 0060 the reverse is not refused while a user holds a v6.1 role: it
only revokes the two v6.2 grants, never a role or a catalogue row. Frozen data: no application code is imported
(only the frozen constants of migrations 0054 / 0060).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "6.2"
PREVIOUS_VERSION = "6.1"
DECISION = "DEC-017"  # the decision that releases the grant (the catalogue row stays DEC-094)

_v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
_v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
WHO: str = _v60.WHO
WHM: str = _v60.WHM

# permission -> holders granted by v6.2 (= the 0054 section-14 cell, checked below)
GRANTS: dict[str, tuple[str, ...]] = {
    "warehouse.receipt.post": (WHO, WHM),
}
# permission -> why it stays granted to nobody in v6.2
STILL_WITHHELD: dict[str, str] = {
    "supply.requirement.run": (
        "startRequirementRun stays PLANNED (input assembly not built, not routed); DEC-017 (b) and DEC-106 (a) "
        "are APPROVED, so the grant to its section-14 holders follows the step that implements the run"
    ),
    "qa.material_hold.release": _v61.STILL_WITHHELD["qa.material_hold.release"],
}
# DEC-098 (a): new catalogue row(s) of v6.2 - action -> (description_fa, mfa_step_up, business_approval,
# maker_checker), the same shape as 0054.PERMISSIONS
NEW_PERMISSION_DECISION = "DEC-098"
NEW_PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    "warehouse.gap.cancel": ("لغو پرونده GAP", False, False, False),
}
NEW_GRANTS: dict[str, tuple[str, ...]] = {
    "warehouse.gap.cancel": (WHM,),
}
# action -> (v6.0 label, v6.2 label)
RELABEL: dict[str, tuple[str, str]] = {
    "warehouse.gap.close": ("بستن یا لغو پرونده GAP", "بستن پرونده GAP"),
}
ROLES: tuple[str, ...] = (WHO, WHM)

assert set(GRANTS) | set(STILL_WITHHELD) == set(_v61.STILL_WITHHELD)
assert all("DEC-017" in _v60.WITHHELD[a] for a in GRANTS)  # withheld in v6.1 only because DEC-017 was open
assert all(set(_v60.MATRIX[a]) == set(codes) for a, codes in GRANTS.items())
assert {c for codes in GRANTS.values() for c in codes} == set(ROLES)
assert set(ROLES) <= set(_v61.ROLES)  # both on 6.1 before this migration
assert not any(
    _v60.PERMISSIONS[a][1] or _v60.PERMISSIONS[a][2] for a in GRANTS
)  # no MFA / BA: no owner guard
assert set(NEW_GRANTS) == set(NEW_PERMISSIONS) and not set(NEW_PERMISSIONS) & set(_v60.PERMISSIONS)
assert not any(v[1] or v[2] or v[3] for v in NEW_PERMISSIONS.values())  # no flag: no owner guard
assert {c for codes in NEW_GRANTS.values() for c in codes} <= set(ROLES)
assert all(_v60.PERMISSIONS[a][0] == old for a, (old, _new) in RELABEL.items())


def _present(apps: Any, db: str) -> bool:
    """The 0054 catalogue and the two roles exist (keeps the migration total on a partial catalogue)."""
    role = apps.get_model("platform_core", "Role")
    permission = apps.get_model("platform_core", "Permission")
    return bool(
        role.objects.using(db).filter(code__in=list(ROLES)).count() == len(ROLES)
        and permission.objects.using(db).filter(action__in=list(GRANTS)).count() == len(GRANTS)
    )


def _set_versions(apps: Any, schema_editor: Any, version: str) -> None:
    role = apps.get_model("platform_core", "Role")
    db = schema_editor.connection.alias
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code__in=list(ROLES)).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _present(apps, db):
        return
    role = apps.get_model("platform_core", "Role")
    permission = apps.get_model("platform_core", "Permission")
    role_permission = apps.get_model("platform_core", "RolePermission")
    for action, (desc, mfa, ba, sod) in NEW_PERMISSIONS.items():  # DEC-098 (a): the cancel row
        permission.objects.using(db).create(
            action=action,
            module=action.split(".")[0],
            description_fa=desc,
            sensitivity="",
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=NEW_PERMISSION_DECISION,
        )
    for action, (_old, new) in RELABEL.items():
        permission.objects.using(db).filter(action=action).update(description_fa=new)
    # ACTIVE roles: owner-only bypass of the frozen-grant guard (this transaction only)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in {**GRANTS, **NEW_GRANTS}.items():
        for code in codes:
            role_permission.objects.using(db).create(
                role=role.objects.using(db).get(code=code),
                permission_id=action,
                grant_mode="SCOPE",
                max_sensitivity="",
            )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, MATRIX_VERSION)


def unseed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _present(apps, db):
        return
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in {**GRANTS, **NEW_GRANTS}.items():
        schema_editor.execute(
            "DELETE FROM platform_role_permission rp USING platform_role r "
            "WHERE r.id = rp.role_id AND rp.permission_action = %s AND r.code = ANY(%s)",
            [action, list(codes)],
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    # raw DELETE (as 0054): only the v6.2 row of DEC-098; refused by its FKs if anything else points to it
    schema_editor.execute(
        "DELETE FROM platform_permission WHERE action = ANY(%s) AND decision_id = %s AND matrix_version = %s",
        [list(NEW_PERMISSIONS), NEW_PERMISSION_DECISION, MATRIX_VERSION],
    )
    permission = apps.get_model("platform_core", "Permission")
    for action, (old, _new) in RELABEL.items():
        permission.objects.using(db).filter(action=action).update(description_fa=old)
    _set_versions(apps, schema_editor, PREVIOUS_VERSION)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0060_dec015_matrix_v61"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
