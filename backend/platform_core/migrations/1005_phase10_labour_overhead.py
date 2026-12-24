"""PHASE_10 / 10.3b: labour rate runs and overhead per labour minute. TEMPORARY NUMBER, see 1001.

* ``hr_labour_rate_run.reveals_pay``: does the rate, together with the visible ones, give somebody's pay away
  (P10-D8, REV-1081)? The table is append-only (1002), so the answer never changes. A run of before this column
  was never compared: it gets TRUE (hidden).
* One overhead card per driver (two would be two rates for one day), an overhead line may say RATE_MISSING
  without a card, and a priced overhead line names the card and number of its rate revision (trigger).
* Matrix v10.1: ``hr.labour_rate.run`` for ``hr_officer`` (withheld by 1004; our own choice until the employer
  answers), and the approvers of a pay change (DEC-022, employer card 2026-12-23 10:32 UTC): the performance
  stage for the existing role ``production_manager``, the management stage for ``owner_admin``, each with the
  right to list, open and decide a request. ``hr.payroll.read`` is NOT given to the production manager. Nobody
  is assigned. Same owner-only bypass as 1004 for the ACTIVE roles.
* ``owner_admin`` is TECHNICAL, so the two business approvals he gets join the explicit exception of DEC-003 in
  the three guard functions (bodies of 0060, 32 -> 34 pairs), as 0033, 0042, 0049, 0054 and 0060 did.

Reverse: **refused** (``PHASE10_LABOUR_ROLLBACK_REFUSED``) while a labour rate run or an OVERHEAD estimate line
exists: the column decides who may see a rate, and the old CHECK does not know the new lines. Otherwise
everything of before is restored. Frozen data: no application code is imported.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from typing import Any

from django.db import migrations, models
from django.db.models import Q

MATRIX_VERSION = "10.1"
PREVIOUS_VERSIONS = {"hr_officer": "10.0", "owner_admin": "10.0", "production_manager": "6.0"}
GRANTS: dict[str, tuple[str, ...]] = {
    "hr.labour_rate.run": ("hr_officer",),
    "hr.payroll_request.read": ("production_manager", "owner_admin"),
    "hr.payroll_request.decide": ("production_manager", "owner_admin"),
    "hr.payroll_performance.decide": ("production_manager",),
    "hr.payroll_management.decide": ("owner_admin",),
}
_v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
V101_OWNER_BA: str = (
    _v61.V61_OWNER_BA + ",\n           'hr.payroll_request.decide', 'hr.payroll_management.decide'"
)
OWNER_REVERSE_SQL: str = _v61.FORWARD_SQL  # the guard bodies as 0060 left them (byte-identical)
OWNER_FORWARD_SQL = OWNER_REVERSE_SQL.replace(_v61.V61_OWNER_BA, V101_OWNER_BA).replace(
    "+ DEC-094 (matrix v6.0) + DEC-015 (matrix v6.1): owner_admin holds exactly these 32",
    "+ DEC-094 + DEC-015 (matrix v6.1) + DEC-022 (matrix v10.1): owner_admin holds exactly these 34",
)
assert OWNER_FORWARD_SQL.count(V101_OWNER_BA) == 3
assert "exactly these 34" in OWNER_FORWARD_SQL
USED = {
    "hr_labour_rate_run": "SELECT EXISTS (SELECT 1 FROM public.hr_labour_rate_run)",
    "costing_estimate_line": "SELECT EXISTS (SELECT 1 FROM public.costing_estimate_line "
    "WHERE component = 'OVERHEAD' AND (rate_revision_id IS NOT NULL OR problem = 'RATE_MISSING'))",
}

GUARD_FWD = """
CREATE FUNCTION phase10_overhead_line_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.costing_rate_revision
                    WHERE id = NEW.rate_revision_id AND card_id = NEW.source_id
                      AND revision_no = NEW.source_revision_no) THEN
        RAISE EXCEPTION 'ck_costing_estimate_line_overhead_source: a priced overhead line names the card and the number of its rate revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_estimate_line_overhead BEFORE INSERT ON public.costing_estimate_line
    FOR EACH ROW WHEN (NEW.component = 'OVERHEAD' AND NEW.rate_revision_id IS NOT NULL)
    EXECUTE FUNCTION phase10_overhead_line_guard();
"""
GUARD_REV = """
DROP TRIGGER IF EXISTS trg_costing_estimate_line_overhead ON public.costing_estimate_line;
DROP FUNCTION IF EXISTS phase10_overhead_line_guard();
"""

SOURCED = Q(source_id__isnull=False, source_revision_no__isnull=False, source_revision_no__gte=1)
UNSOURCED = Q(
    source_id__isnull=True,
    source_revision_no__isnull=True,
    problem__isnull=False,
    problem__in=["TIME_STANDARD_MISSING", "COMPONENT_POLICY_MISSING", "BOM_INCOMPLETE"],
)
NO_OVERHEAD_RATE = Q(
    source_id__isnull=True,
    source_revision_no__isnull=True,
    source_kind="OVERHEAD_DRIVER",
    problem__isnull=False,
    problem="RATE_MISSING",
)


@contextmanager
def _open_roles(schema_editor: Any, versions: dict[str, str]) -> Iterator[None]:
    """The grants of the ACTIVE roles may change inside; afterwards they have the matrix ``versions``."""
    run = schema_editor.execute
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    yield
    run("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    run("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    run("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        run("UPDATE platform_role SET matrix_version = %s WHERE code = %s", [version, code])
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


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


def forward(apps: Any, schema_editor: Any) -> None:
    """The refusal is the first step of the reverse."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    used = []
    with schema_editor.connection.cursor() as cur:
        for table, query in USED.items():
            cur.execute(query)
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE10_LABOUR_ROLLBACK_REFUSED: rows of this migration exist in " + ", ".join(used)
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1004_phase10_matrix_v100"),
    ]

    operations = [
        migrations.AddField(
            model_name="labourraterun",
            name="reveals_pay",
            field=models.BooleanField(default=True),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="labourraterun",
            constraint=models.CheckConstraint(
                condition=Q(small_group=False) | Q(reveals_pay=True), name="ck_hr_labour_rate_run_reveals_pay"
            ),
        ),
        migrations.AddConstraint(
            model_name="ratecard",
            constraint=models.UniqueConstraint(
                fields=["overhead_driver"],
                condition=Q(overhead_driver__isnull=False),
                name="uq_costing_rate_card_driver",
            ),
        ),
        migrations.RemoveConstraint(model_name="estimateline", name="ck_costing_estimate_line_source"),
        migrations.AddConstraint(
            model_name="estimateline",
            constraint=models.CheckConstraint(
                condition=SOURCED | UNSOURCED | NO_OVERHEAD_RATE, name="ck_costing_estimate_line_source"
            ),
        ),
        migrations.RunSQL(sql=GUARD_FWD, reverse_sql=GUARD_REV),
        migrations.RunSQL(sql=OWNER_FORWARD_SQL, reverse_sql=OWNER_REVERSE_SQL),
        migrations.RunPython(grant, revoke),
        migrations.RunPython(forward, refuse_while_used),  # last here, so first in the reverse
    ]
