"""Matrix v10.2 (PHASE_10 / 10.3h): P10-D16 (a), PROVISIONAL (DEC-068 default, 2026-12-24 23:25 UTC). TEMPORARY
NUMBER, see 1001.

``costing.estimate.review`` also for ``owner_admin``. Which estimate he or the finance manager may review is a
rule of the engine (``costing/estimates.py``), not of the matrix. With it the three reads he needs to decide on
the amounts: the estimate, its total and its lines. That is our reading of option (a), no separate answer. The
amounts behind a hidden labour rate also need ``hr.payroll.read`` with a fresh MFA, which he holds since 1004.

None of the four is a business approval (1004), so the explicit exception of DEC-003 stays at 34 pairs and no
guard function changes. Nothing of rates, prices or offers, no new role, nobody is assigned. Same owner-only
bypass as 1005 for the ACTIVE role.

Reverse: the four grants are removed and the owner is back on 10.1. It is not refused: it takes no role from anybody and
leaves every review that was done. Frozen data: no application code is imported.
"""

from importlib import import_module
from typing import Any

from django.db import migrations

MATRIX_VERSION = "10.2"
PREVIOUS_VERSIONS = {"owner_admin": "10.1"}
GRANTS: dict[str, tuple[str, ...]] = {
    "costing.estimate.review": ("owner_admin",),
    "costing.estimate.read": ("owner_admin",),
    "costing.margin.read": ("owner_admin",),
    "costing.breakdown.read": ("owner_admin",),
}
_open_roles = import_module("platform_core.migrations.1005_phase10_labour_overhead")._open_roles


def grant(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    roles = {r.code: r for r in apps.get_model("platform_core", "Role").objects.using(db).all()}
    with _open_roles(schema_editor, dict.fromkeys(PREVIOUS_VERSIONS, MATRIX_VERSION)):
        for action, codes in GRANTS.items():
            for code in codes:
                apps.get_model("platform_core", "RolePermission").objects.using(db).create(
                    role=roles[code], permission_id=action, grant_mode="SCOPE", max_sensitivity=""
                )


def revoke(apps: Any, schema_editor: Any) -> None:
    with _open_roles(schema_editor, PREVIOUS_VERSIONS):
        for action, codes in GRANTS.items():
            schema_editor.execute(
                "DELETE FROM platform_role_permission WHERE permission_action = %s "
                "AND role_id IN (SELECT id FROM platform_role WHERE code = ANY(%s))",
                [action, list(codes)],
            )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1006_phase10_jobs"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
