"""Matrix v6.3 (PHASE_04 engine / matrix after the PHASE_06 Gate packet): DEC-011 time-study method sheet, signed by
Engineering and Production (1405/10/03; control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC), item 5: "the head
of engineering approves and PLANNING publishes" (read as the planning manager). Reversible, additive seed in the
style of 0060 / 0061; no new role, no new catalogue row, no flag change.

* ``engineering.time_standard.publish`` moves from ``production_manager`` (matrix v4.0, 0042, DEC-074) to
  ``planning_manager`` (``MOVE``). The permission keeps its flags (MFA + BA + SoD) and its v4.0 label; publisher !=
  approver != maker stays (DB CHECK of 0039 + engine).
* ``planning_manager`` also gets the two reads a publisher needs to see what he publishes (``READS``):
  ``engineering.time_standard.read`` and ``engineering.time_study.read`` (the standards live on the time-study
  page). No write besides the publication.
* ``engineering.time_standard.approve`` is unchanged (``owner_admin``, ``engineering_approver`` - the head of
  engineering; the owner's direct grant is the DEC-074 exception and is not touched here).

The two touched roles move to ``matrix_version`` 6.3 (``production_manager`` from 6.0, ``planning_manager`` from
5.0); every other role keeps its version. Same owner-only bypass as 0054 / 0060 / 0061 for the ACTIVE roles (grants
and ``matrix_version`` are frozen): the schema owner disables the guard trigger for the statements inside this
migration transaction; the runtime DB role cannot (ops/db/roles_check.sh). No user is assigned (DEC-003).

Reverse: removes exactly the three planning-manager grants, gives the publication back to the production manager
and restores the two previous versions (no SQL guard body changes, so the schema diff after a round trip is
empty). Not refused while a user holds a v6.3 role (like 0060 / 0061: only grants move, never a role or a row).
Frozen data: no application code is imported (only the frozen constants of migrations 0042 / 0049).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "6.3"
DECISION = "DEC-011"

_v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
PM: str = _v40.PM  # production_manager
PLM: str = _v50.PLM  # planning_manager
PUBLISH = "engineering.time_standard.publish"

# permission -> (from roles, to roles)
MOVE: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    PUBLISH: ((PM,), (PLM,)),
}
# permission -> roles that gain it (reads the publisher needs)
READS: dict[str, tuple[str, ...]] = {
    "engineering.time_standard.read": (PLM,),
    "engineering.time_study.read": (PLM,),
}
GRANTS: dict[str, tuple[str, ...]] = {**{a: to for a, (_frm, to) in MOVE.items()}, **READS}
REVOKES: dict[str, tuple[str, ...]] = {a: frm for a, (frm, _to) in MOVE.items()}
# role -> matrix version before v6.3 (0054 moved production_manager to 6.0; planning_manager stayed on 5.0)
PREVIOUS_VERSIONS: dict[str, str] = {PM: "6.0", PLM: "5.0"}
ROLES: tuple[str, ...] = tuple(PREVIOUS_VERSIONS)

assert _v40.GRANTS[PUBLISH] == (PM,)  # v4.0: the production manager alone publishes
assert all(a in _v40.GRANTS for a in GRANTS)  # catalogue rows of 0042 (no new row)
assert not any(PLM in _v40.GRANTS[a] for a in GRANTS)  # planning_manager held none of them
assert _v40.PERMISSIONS[PUBLISH][1:] == (True, True, True)  # MFA + BA + SoD, unchanged


def _present(apps: Any, db: str) -> bool:
    """The two roles and the 0042 rows exist (keeps the migration total on a partial catalogue)."""
    role = apps.get_model("platform_core", "Role")
    permission = apps.get_model("platform_core", "Permission")
    return bool(
        role.objects.using(db).filter(code__in=list(ROLES)).count() == len(ROLES)
        and permission.objects.using(db).filter(action__in=list(GRANTS)).count() == len(GRANTS)
    )


def _set_versions(apps: Any, schema_editor: Any, versions: dict[str, str]) -> None:
    role = apps.get_model("platform_core", "Role")
    db = schema_editor.connection.alias
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        role.objects.using(db).filter(code=code).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def _delete(schema_editor: Any, grants: dict[str, tuple[str, ...]]) -> None:
    for action, codes in grants.items():
        schema_editor.execute(
            "DELETE FROM platform_role_permission rp USING platform_role r "
            "WHERE r.id = rp.role_id AND rp.permission_action = %s AND r.code = ANY(%s)",
            [action, list(codes)],
        )


def _create(apps: Any, db: str, grants: dict[str, tuple[str, ...]]) -> None:
    role = apps.get_model("platform_core", "Role")
    role_permission = apps.get_model("platform_core", "RolePermission")
    for action, codes in grants.items():
        for code in codes:
            role_permission.objects.using(db).create(
                role=role.objects.using(db).get(code=code),
                permission_id=action,
                grant_mode="SCOPE",
                max_sensitivity="",
            )


def _move(apps: Any, schema_editor: Any, *, drop: dict[str, tuple[str, ...]], add: dict[str, Any]) -> None:
    db = schema_editor.connection.alias
    # ACTIVE roles: owner-only bypass of the frozen-grant guard (this transaction only)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    _delete(schema_editor, drop)
    _create(apps, db, add)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")


def seed(apps: Any, schema_editor: Any) -> None:
    if not _present(apps, schema_editor.connection.alias):
        return
    _move(apps, schema_editor, drop=REVOKES, add=GRANTS)
    _set_versions(apps, schema_editor, dict.fromkeys(ROLES, MATRIX_VERSION))


def unseed(apps: Any, schema_editor: Any) -> None:
    if not _present(apps, schema_editor.connection.alias):
        return
    _move(apps, schema_editor, drop=GRANTS, add=REVOKES)
    _set_versions(apps, schema_editor, PREVIOUS_VERSIONS)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0061_dec017_matrix_v62"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
