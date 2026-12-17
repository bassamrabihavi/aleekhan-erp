"""DEC-073 (a) PROVISIONAL (DEC-068 default, applied 2026-12-16; control/decisions/DEC-069_PACKET.md): an
``engineering_approver`` may re-queue a FAILED DXF extraction run (PHASE_03 / 03.6; reversible).

Schema (``engineering_dxf_extraction_run``):

* ``attempt_no`` (1..3, default 1) and ``retry_of`` (the FAILED run this attempt re-queues; PROTECT FK, unique:
  one re-queue per failed run). The input key ``uq_engineering_dxf_run_input`` becomes (artifact, rule
  version, parser version, attempt); ``ck_engineering_dxf_run_attempt_chain``: attempt 1 has no predecessor,
  attempt n > 1 has one. ``ck_engineering_dxf_run_attempt_range``: at most 3 attempts (the decision's number).
* Guard trigger ``trg_engineering_dxf_run_attempt_guard``: a re-queued run continues a FAILED run of the same
  artifact, bytes, rule and parser version with attempt = predecessor + 1; ``attempt_no`` / ``retry_of_id``
  never change after insert. The failed run itself is never touched (FAILED stays terminal, 0031).
* The new FK gets the 0031 ``fk_`` name (restored on reverse).

Matrix v3.2 (additive seed): new permission ``engineering.extraction_run.retry`` (decision DEC-073; no MFA /
BA / SoD flag: an operational re-queue, not a business approval), granted to ``engineering_approver`` only (grant
mode SCOPE, GLOBAL assignments as every v3.x cell); that role moves 3.1 -> 3.2. Same owner-only bypass as
0033 / 0036 for the ACTIVE role (the runtime DB role cannot).

Reverse: removes the grant and the permission, puts the role back to 3.1, drops the guard, the constraints and
the columns and restores the three-column input key. PostgreSQL refuses it once a second attempt exists (the old
unique key would be violated): a used retry history needs a compensation plan, never a silent delete.
Frozen data: no application code imported (0031 helpers only).
"""

from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models

G31 = import_module("platform_core.migrations.0031_phase03_db_guards")
TABLE = "engineering_dxf_extraction_run"
FK_COLS = ["retry_of_id"]
MATRIX_VERSION = "3.2"
PREVIOUS_VERSION = "3.1"
ROLE = "engineering_approver"
ACTION = "engineering.extraction_run.retry"
DESCRIPTION_FA = "ارسال دوباره اجرای ناموفق استخراج DXF (حداکثر ۳ تلاش)"
DECISION = "DEC-073"

GUARD_SQL = """
CREATE FUNCTION engineering_dxf_run_attempt_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    p record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.attempt_no IS DISTINCT FROM OLD.attempt_no OR NEW.retry_of_id IS DISTINCT FROM OLD.retry_of_id THEN
            RAISE EXCEPTION 'ck_engineering_dxf_run_attempt_frozen: attempt_no / retry_of never change'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.retry_of_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT state, dxf_artifact_id, source_sha256, rule_version, parser_version, attempt_no INTO p
      FROM public.engineering_dxf_extraction_run WHERE id = NEW.retry_of_id;
    IF p.state IS DISTINCT FROM 'FAILED'
       OR p.dxf_artifact_id IS DISTINCT FROM NEW.dxf_artifact_id
       OR p.source_sha256 IS DISTINCT FROM NEW.source_sha256
       OR p.rule_version IS DISTINCT FROM NEW.rule_version
       OR p.parser_version IS DISTINCT FROM NEW.parser_version
       OR NEW.attempt_no IS DISTINCT FROM p.attempt_no + 1 THEN
        RAISE EXCEPTION 'ck_engineering_dxf_run_retry_of_failed: a re-queued run continues a FAILED run of the same input (DEC-073)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_engineering_dxf_run_attempt_guard BEFORE INSERT OR UPDATE ON public.engineering_dxf_extraction_run
    FOR EACH ROW EXECUTE FUNCTION engineering_dxf_run_attempt_guard();
"""
DROP_GUARD_SQL = """
DROP TRIGGER IF EXISTS trg_engineering_dxf_run_attempt_guard ON public.engineering_dxf_extraction_run;
DROP FUNCTION IF EXISTS engineering_dxf_run_attempt_guard();
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """0031 naming convention for the new FK of ``retry_of_id`` (only that one)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(G31.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")) or list(cols) != FK_COLS or contype != "f":
                continue
            new = G31._conventional("fk", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{G31._q(table)} RENAME CONSTRAINT {G31._q(conname)} TO {G31._q(new)}"
            )
            comment = G31._lit(G31.COMMENT_PREFIX + conname)
            cur.execute(f"COMMENT ON CONSTRAINT {G31._q(new)} ON public.{G31._q(table)} IS {comment}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(G31.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, _contype, cols, comment in cur.fetchall():
            if list(cols) == FK_COLS and comment and comment.startswith(G31.COMMENT_PREFIX):
                old = comment.removeprefix(G31.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G31._q(conname)} ON public.{G31._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G31._q(table)} RENAME CONSTRAINT {G31._q(conname)} TO {G31._q(old)}"
                )


def _seeded(apps: Any, db: str) -> bool:
    return bool(apps.get_model("platform_core", "Role").objects.using(db).filter(code=ROLE).exists())


def seed_matrix(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _seeded(apps, db):  # catalogue not seeded (keeps the migration total)
        return
    permission = apps.get_model("platform_core", "Permission")
    role = apps.get_model("platform_core", "Role")
    role_permission = apps.get_model("platform_core", "RolePermission")
    permission.objects.using(db).create(
        action=ACTION,
        module="engineering",
        description_fa=DESCRIPTION_FA,
        sensitivity="",
        mfa_step_up=False,
        business_approval=False,
        maker_checker=False,
        matrix_version=MATRIX_VERSION,
        decision_id=DECISION,
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    role_permission.objects.using(db).create(
        role=role.objects.using(db).get(code=ROLE),
        permission_id=ACTION,
        grant_mode="SCOPE",
        max_sensitivity="",
    )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code=ROLE).update(matrix_version=MATRIX_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def unseed_matrix(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _seeded(apps, db):
        return
    role = apps.get_model("platform_core", "Role")
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("DELETE FROM platform_role_permission WHERE permission_action = %s", [ACTION])
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    role.objects.using(db).filter(code=ROLE).update(matrix_version=PREVIOUS_VERSION)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
    schema_editor.execute("DELETE FROM platform_permission WHERE action = %s", [ACTION])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0037_phase03_integration"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="dxfextractionrun",
            name="uq_engineering_dxf_run_input",
        ),
        migrations.AddField(
            model_name="dxfextractionrun",
            name="attempt_no",
            field=models.SmallIntegerField(db_default=1),
        ),
        migrations.AddField(
            model_name="dxfextractionrun",
            name="retry_of",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dxfextractionrun",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.UniqueConstraint(
                fields=("dxf_artifact", "rule_version", "parser_version", "attempt_no"),
                name="uq_engineering_dxf_run_input",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.UniqueConstraint(fields=("retry_of",), name="uq_engineering_dxf_run_retry_of"),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("attempt_no__gte", 1), ("attempt_no__lte", 3)),
                name="ck_engineering_dxf_run_attempt_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("attempt_no", 1), ("retry_of__isnull", True)),
                    models.Q(("attempt_no__gt", 1), ("retry_of__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_run_attempt_chain",
            ),
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(GUARD_SQL, DROP_GUARD_SQL),
        migrations.RunPython(seed_matrix, unseed_matrix),
    ]
