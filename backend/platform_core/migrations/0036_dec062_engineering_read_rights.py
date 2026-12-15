"""Permission matrix v3.1 (employer decision of 2026-12-15, DECISION_LOG "DEC-062 amendment (engineering roles read
documents and products)"; PHASE_03 / 03.5; reversible, additive seed).

* ``engineering_officer`` and ``engineering_approver`` get READ-ONLY ``platform.document.read`` and
  ``identity.product.read`` (four grants). No write, approve, release or issue cell is added; no other role changes.
  Found by the 03.5 E2E run: the DXF register dialog and the die / cliche / package pages list the documents and the
  styles the person can read, so the approved engineering roles alone could not use them.
* Grant mode SCOPE (GLOBAL assignments, as every v3.0 cell). ``platform.document.read`` is record-scoped by
  sensitivity: the cap is S2 - the level of the engineering documents (DXF designs are S2, section 9) and the cap of
  the other non-document read roles (``management_viewer``, ``unit_manager``, 0010). The decision is silent on the
  cap; S2 is the least privilege that serves the pages (reported; a wider cap needs an employer answer).
  ``identity.product.read`` carries no sensitivity (as in 0022).
* Both roles move to ``matrix_version`` 3.1; the permissions keep their own versions (existing permissions).

Same owner-only bypass as 0014/0015/0017/0022/0024/0027/0033 for the ACTIVE roles (grants and ``matrix_version``
are frozen): the schema owner disables the guard trigger for one statement inside the migration transaction; the
runtime DB role cannot (roles_check.sh).

Reverse: removes exactly these four grants and puts both roles back to 3.0 (exact inverse).
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

MATRIX_VERSION = "3.1"
PREVIOUS_VERSION = "3.0"
ENG = "engineering_officer"
ENGA = "engineering_approver"
ROLES = (ENG, ENGA)
DOCUMENT_READ = "platform.document.read"
PRODUCT_READ = "identity.product.read"
# action -> max_sensitivity of the grant (grant mode SCOPE)
ADDED_GRANTS: dict[str, str] = {DOCUMENT_READ: "S2", PRODUCT_READ: ""}


def _seeded(apps: Any, db: str) -> bool:
    role = apps.get_model("platform_core", "Role")
    permission = apps.get_model("platform_core", "Permission")
    return bool(
        role.objects.using(db).filter(code__in=ROLES).count() == len(ROLES)
        and permission.objects.using(db).filter(action__in=list(ADDED_GRANTS)).count() == len(ADDED_GRANTS)
    )


def forward(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    role = apps.get_model("platform_core", "Role")
    role_permission = apps.get_model("platform_core", "RolePermission")
    if not _seeded(apps, db):  # catalogue not seeded (keeps the migration total)
        return
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, cap in ADDED_GRANTS.items():
        for code in ROLES:
            role_permission.objects.using(db).create(
                role=role.objects.using(db).get(code=code),
                permission_id=action,
                grant_mode="SCOPE",
                max_sensitivity=cap,
            )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code__in=ROLES).update(matrix_version=MATRIX_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def backward(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    role = apps.get_model("platform_core", "Role")
    if not _seeded(apps, db):
        return
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute(
        "DELETE FROM platform_role_permission WHERE permission_action = ANY(%s) AND role_id IN "
        "(SELECT id FROM platform_role WHERE code = ANY(%s))",
        [list(ADDED_GRANTS), list(ROLES)],
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code__in=ROLES).update(matrix_version=PREVIOUS_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0035_dec008_die_code_reissue"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
