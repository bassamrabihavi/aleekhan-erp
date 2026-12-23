"""PHASE_10 / 10.3b: labour rate runs and overhead per labour minute. TEMPORARY NUMBER, see 1001.

* ``hr_labour_rate_run.reveals_pay``: does the rate, together with the visible ones, give somebody's pay away
  (P10-D8, REV-1081)? The table is append-only (1002), so the answer never changes. A run of before this column
  was never compared: it gets TRUE (hidden).
* One overhead card per driver (two would be two rates for one day), an overhead line may say RATE_MISSING
  without a card, and a priced overhead line names the card and number of its rate revision (trigger).
* Matrix v10.1: ``hr.labour_rate.run`` for ``hr_officer`` (withheld by 1004). Our own choice until the employer
  answers. Nobody is assigned. Same owner-only bypass as 1004 for the ACTIVE role.

Reverse: **refused** (``PHASE10_LABOUR_ROLLBACK_REFUSED``) while a labour rate run or an OVERHEAD estimate line
exists: the column decides who may see a rate, and the old CHECK does not know the new lines. Otherwise
everything of before is restored. Frozen data: no application code is imported.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from django.db import migrations, models
from django.db.models import Q

MATRIX_VERSION = "10.1"
PREVIOUS_VERSION = "10.0"
ROLE = "hr_officer"
ACTION = "hr.labour_rate.run"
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
def _open_role(schema_editor: Any, version: str) -> Iterator[None]:
    """The grants of the ACTIVE role may change inside; afterwards it has the matrix ``version``."""
    run = schema_editor.execute
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    yield
    run("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    run("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    run("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    run("UPDATE platform_role SET matrix_version = %s WHERE code = %s", [version, ROLE])
    run("SET CONSTRAINTS ALL IMMEDIATE")
    run("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def grant(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    role = apps.get_model("platform_core", "Role").objects.using(db).get(code=ROLE)
    with _open_role(schema_editor, MATRIX_VERSION):
        apps.get_model("platform_core", "RolePermission").objects.using(db).create(
            role=role, permission_id=ACTION, grant_mode="SCOPE", max_sensitivity=""
        )


def revoke(apps: Any, schema_editor: Any) -> None:
    with _open_role(schema_editor, PREVIOUS_VERSION):
        schema_editor.execute(
            "DELETE FROM platform_role_permission WHERE permission_action = %s "
            "AND role_id = (SELECT id FROM platform_role WHERE code = %s)",
            [ACTION, ROLE],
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
        migrations.RunPython(grant, revoke),
        migrations.RunPython(forward, refuse_while_used),  # last here, so first in the reverse
    ]
