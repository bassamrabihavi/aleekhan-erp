"""PHASE_08 / 08.5e (WORK-AHEAD): permission matrix 8.2, two blocks of read rights for the quality pages; reversible and
additive. Temporary number, see ``0800_phase08_quality_core``. This is the last migration of PHASE_08.

No permission is new, no user is assigned (DEC-003), nobody gets a right to write or to decide. The blocks do not know
each other: to take one back, delete its line in :data:`BLOCKS` (before the merge) or write a migration that takes its
cells away.

* :data:`MATERIAL_NAMES`, **PROVISIONAL** (employer card, default of DEC-068 after two hours; DEC-187): the
  material inspector, the product inspector and the quality manager read the material master: code, name, units, other
  spellings. It has no stock, no price, no supplier and no customer.
* :data:`INSTRUMENTS`, **PROVISIONAL** (DEC-189, default of DEC-068 after two hours): the product inspector reads the measuring instruments and their
  calibration. Without it he cannot send an inspection whose standard asks for an instrument.

Asked for, **not** granted because the existing right opens more than that (docs/discovery/PHASE_08_INTEGRATION_NOTES.md,
section 68): ``warehouse.snapshot.read`` (every movement of every item in Rahkaran), ``production.batch.read`` (the boards,
quantities and work orders of Production), ``identity.serial.read`` (customer, order and ordered quantity).

Forward **refused** (``PHASE08_MATRIX_VERSION_CONFLICT``) when a role is not at the version that this matrix builds on.
Reverse: removes exactly these cells and gives every role its former version. Frozen data: no application code is imported.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "8.2"
QAI = "qa_inspector"
QCI = "qc_inspector"
QM = "quality_manager"
# (role, existing permission)
Cells = tuple[tuple[str, str], ...]
MATERIAL_NAMES: Cells = (
    (QAI, "material.master.read"),
    (QCI, "material.master.read"),
    (QM, "material.master.read"),
)
INSTRUMENTS: Cells = ((QCI, "maintenance.instrument.read"),)
BLOCKS: dict[str, Cells] = {
    "material_names": MATERIAL_NAMES,
    "instruments": INSTRUMENTS,
}
CELLS: Cells = tuple(cell for cells in BLOCKS.values() for cell in cells)
# role -> matrix version before this one
PREVIOUS_VERSIONS: dict[str, str] = {role: "8.1" for role, _action in CELLS}


def _roles(apps: Any, db: str) -> dict[str, Any]:
    """The roles of the cells that exist; where the earlier catalogue is not seeded one is missing."""
    found = apps.get_model("platform_core", "Role").objects.using(db).filter(code__in=list(PREVIOUS_VERSIONS))
    return {r.code: r for r in found}


def _set_versions(apps: Any, schema_editor: Any, versions: dict[str, str]) -> None:
    role = apps.get_model("platform_core", "Role").objects.using(schema_editor.connection.alias)
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        role.filter(code=code).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    roles = _roles(apps, db)
    permission = apps.get_model("platform_core", "Permission").objects.using(db)
    known = set(permission.filter(action__in=[a for _r, a in CELLS]).values_list("action", flat=True))
    if (
        len(roles) < len(PREVIOUS_VERSIONS) or not known
    ):  # earlier catalogue not seeded (keeps the migration total)
        return
    for code, r in roles.items():
        if r.matrix_version != PREVIOUS_VERSIONS[code]:
            raise RuntimeError(
                f"PHASE08_MATRIX_VERSION_CONFLICT: role {code} is at matrix {r.matrix_version}, expected "
                f"{PREVIOUS_VERSIONS[code]}; a later version of another phase is not overwritten"
            )
    grant = apps.get_model("platform_core", "RolePermission").objects.using(db)
    # ACTIVE roles: owner-only bypass of the frozen-grant guard, inside this transaction (as 0803)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for code, action in CELLS:
        if action in known:
            grant.create(role=roles[code], permission_id=action, grant_mode="SCOPE", max_sensitivity="")
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, dict.fromkeys(roles, MATRIX_VERSION))


def unseed(apps: Any, schema_editor: Any) -> None:
    moved = [
        c
        for c, r in _roles(apps, schema_editor.connection.alias).items()
        if r.matrix_version == MATRIX_VERSION
    ]
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for code, action in CELLS:
        schema_editor.execute(
            "DELETE FROM platform_role_permission g USING platform_role r"
            " WHERE r.id = g.role_id AND r.code = %s AND g.permission_action = %s",
            [code, action],
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, {c: PREVIOUS_VERSIONS[c] for c in moved})


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0810_phase08_remnants_stop_with_the_lot"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
