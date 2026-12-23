"""Matrix v6.1 (PHASE_06 / 06.8): DEC-015 (a) APPROVED by the employer (card 2026-12-23 10:32 UTC;
control/decisions/DECISION_LOG.md) - grant the matrix v6.0 permissions whose ONLY withholding reason was DEC-015
(reversible, additive seed). Source: the section-14 cells already in ``0054.MATRIX`` (no new cell, no new
permission, no new role; the catalogue rows of 0054 keep ``matrix_version`` 6.0 and ``decision_id`` DEC-094).

* ``warehouse.issue.post`` -> ``warehouse_officer``, ``warehouse_manager`` (issue to production, returns).
* ``warehouse.opening.post`` -> ``owner_admin``, ``warehouse_manager`` (opening balance; MFA + BA + SoD: the
  poster is never the count approver / snapshot accountant, engine + 0052 / 0056 guards). The owner's grant is a
  business approval of the explicit DEC-003 exception (DEC-056 ... DEC-094): the exception list of the three
  owner guards (``ck_role_technical_no_business_approval``) grows from the 31 pairs of 0054 to exactly 32, and
  ``authz.policy.OWNER_BA_ACTIONS`` names it. Granting it is the section-14 OA cell, not an admin right.

**Still withheld** (``STILL_WITHHELD``; catalogue rows granted to nobody, 403 for every role):

* ``warehouse.receipt.post`` and ``supply.requirement.run``: DEC-017 (units) is still OPEN (every operation of
  the two stays ``x-aleekhan-blocked-by`` DEC-017; the requirement run also DEC-106).
* ``qa.material_hold.release``: DEC-015 no longer withholds it, but per DEC-143 the quality manager decides on
  releases; the PHASE_08 thread grants it to its new ``quality_manager`` role. The section-14 cell
  (``qa_inspector``) is therefore NOT granted here.

The three touched roles move to ``matrix_version`` 6.1 (``owner_admin``, ``warehouse_officer``,
``warehouse_manager``; every other role keeps its version). Same owner-only bypass as 0033 / 0042 / 0049 / 0054
for the ACTIVE roles (grants and ``matrix_version`` are frozen): the schema owner disables the guard trigger for
the statements inside this migration transaction; the runtime DB role cannot (ops/db/roles_check.sh). No user is
assigned (DEC-003).

Reverse: removes exactly the four grants, puts the three roles back on 6.0 and restores the 0054 guard bodies
byte-identically (empty schema diff after a round trip). Unlike 0054 the reverse is not refused while a user holds
a v6.0 role: it only returns to the v6.0 grants (a revocation of the four v6.1 grants, never of a role or a
catalogue row), so the PHASE_06 rollback rehearsal keeps its 0059 / 0058 / 0054 stop points. Frozen data: no
application code is imported (only the frozen SQL text of migration 0054).
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "6.1"
PREVIOUS_VERSION = "6.0"
DECISION = "DEC-015"  # the decision that releases the two grants (the catalogue rows stay DEC-094)

_v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
OWNER: str = _v60.OWNER
WHO: str = _v60.WHO
WHM: str = _v60.WHM

# permission -> holders granted by v6.1 (= the 0054 section-14 cell, checked below)
GRANTS: dict[str, tuple[str, ...]] = {
    "warehouse.issue.post": (WHO, WHM),
    "warehouse.opening.post": (OWNER, WHM),
}
# permission -> why it stays granted to nobody in v6.1
STILL_WITHHELD: dict[str, str] = {
    "warehouse.receipt.post": "DEC-017 OPEN (units): every operation stays blocked by DEC-017",
    "supply.requirement.run": "DEC-017 OPEN (units; the requirement run also DEC-106)",
    "qa.material_hold.release": (
        "DEC-143: the quality manager decides on releases; granted by the PHASE_08 thread to its new "
        "quality_manager role (not to the section-14 qa_inspector cell)"
    ),
}
ROLES: tuple[str, ...] = (OWNER, WHO, WHM)

assert set(GRANTS) | set(STILL_WITHHELD) == set(_v60.WITHHELD)
assert all(_v60.WITHHELD[a] == ("DEC-015",) for a in GRANTS)  # withheld ONLY because of DEC-015
assert all(set(_v60.MATRIX[a]) == set(codes) for a, codes in GRANTS.items())
assert {c for codes in GRANTS.values() for c in codes} == set(ROLES)

V60_OWNER_BA: str = _v60.V60_OWNER_BA
V61_OWNER_BA = V60_OWNER_BA + ",\n           'warehouse.opening.post'"

REVERSE_SQL: str = _v60.FORWARD_SQL  # the guard bodies as 0054 left them (byte-identical)
assert REVERSE_SQL.count(V60_OWNER_BA) == 3
FORWARD_SQL = (
    REVERSE_SQL.replace(V60_OWNER_BA, V61_OWNER_BA)
    .replace(
        "+ DEC-094 (matrix v6.0): owner_admin holds exactly these 31",
        "+ DEC-094 (matrix v6.0) + DEC-015 (matrix v6.1): owner_admin holds exactly these 32",
    )
    .replace(
        "seven PHASE_05 and five PHASE_06 decisions only).",
        "seven PHASE_05 and six PHASE_06 decisions only).",
    )
)
assert FORWARD_SQL.count(V61_OWNER_BA) == 3
assert FORWARD_SQL.count("owner_admin holds exactly these 32") == 1  # comment of the role-permission guard
assert FORWARD_SQL.count("six PHASE_06 decisions only") == 1  # its HINT


def _present(apps: Any, db: str) -> bool:
    """The 0054 catalogue and the three roles exist (keeps the migration total on a partial catalogue)."""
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
    role_permission = apps.get_model("platform_core", "RolePermission")
    # ACTIVE roles: owner-only bypass of the frozen-grant guard (this transaction only)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in GRANTS.items():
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
    for action, codes in GRANTS.items():
        schema_editor.execute(
            "DELETE FROM platform_role_permission rp USING platform_role r "
            "WHERE r.id = rp.role_id AND rp.permission_action = %s AND r.code = ANY(%s)",
            [action, list(codes)],
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, PREVIOUS_VERSION)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0059_phase06_profile_revision_decision_guard"),
    ]

    operations = [
        # guards first on the way forward (the owner's opening grant must pass the 32-pair exception), last on
        # the way back (the grant is gone before the 31-pair list returns)
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(seed, unseed),
    ]
