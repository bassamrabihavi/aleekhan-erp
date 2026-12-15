"""PHASE_03 / 03.6 Integration (reversible): server-side tracker reader bindings and the DXF extraction job.

* ``engineering_die_tracker_entry`` (REV-0336): ``source_row_no``, ``formula_built`` and the code-register keys
  (``register_product_no`` 4-digit text, ``register_material`` WOOD / METAL, ``register_name_key`` Excel key) of
  the Sheet3 rows, written by the server-side tracker reader; NULL on the other sheets. CHECKs: keys only on
  CODE_REGISTER rows with a row number and the formula flag; 4-digit product text; known material. The 0031
  frozen-content guard keeps them immutable (every column but ``is_duplicate_code``).
* ``engineering_die_code_rule_revision`` (REV-0334): ``golden_batch_id`` (the APPLIED tracker batch the golden
  run read), ``golden_source_sha256`` (its hash), ``golden_formula_rows`` / ``golden_invalid_code_rows`` /
  ``golden_skipped``. The activation CHECK now also needs a golden batch whose hash equals
  ``source_workbook_sha256`` and no skipped formula-built code. The 0031 frozen guard already freezes the new
  columns outside DRAFT.
* Job type ``dxf_extraction`` (not cancellable, not protected): the runner of queued DXF extraction runs.
* The Django name of the new FK gets the 0031 ``fk_`` convention (restored on reverse).

Reverse drops the columns / constraints and the job type; PostgreSQL refuses it once an ACTIVE rule revision or a
linked extraction job exists (PROTECT / CHECK) - a used integration needs a compensation plan, never a silent
delete. Frozen data: no application code imported (0031 helpers only).
"""

from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models

G31 = import_module("platform_core.migrations.0031_phase03_db_guards")
TABLE = "engineering_die_code_rule_revision"
FK_COLS = ["golden_batch_id"]
JOB_TYPE = "dxf_extraction"
JOB_NAME_FA = "استخراج خودکار نامزدهای تیغه از DXF (فقط‌خواندنی)"


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """0031 naming convention for the new FK of ``golden_batch_id`` (only that one)."""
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


def seed_job(apps: Any, schema_editor: Any) -> None:
    job_definition = apps.get_model("platform_core", "JobDefinition")
    job_definition.objects.using(schema_editor.connection.alias).get_or_create(
        job_type=JOB_TYPE, defaults={"name_fa": JOB_NAME_FA, "cancellable": False, "protected": False}
    )


def unseed_job(apps: Any, schema_editor: Any) -> None:
    # plain SQL; a job run linked from an extraction run (PROTECT FK) makes PostgreSQL refuse the delete
    schema_editor.execute("DELETE FROM platform_job_run WHERE job_type = %s", [JOB_TYPE])
    schema_editor.execute("DELETE FROM platform_job_definition WHERE job_type = %s", [JOB_TYPE])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0036_dec062_engineering_read_rights"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="diecoderulerevision",
            name="ck_engineering_die_rule_activation",
        ),
        migrations.AddField(
            model_name="diecoderulerevision",
            name="golden_batch",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.importbatch",
            ),
        ),
        migrations.AddField(
            model_name="diecoderulerevision",
            name="golden_formula_rows",
            field=models.IntegerField(db_default=0),
        ),
        migrations.AddField(
            model_name="diecoderulerevision",
            name="golden_invalid_code_rows",
            field=models.IntegerField(db_default=0),
        ),
        migrations.AddField(
            model_name="diecoderulerevision",
            name="golden_skipped",
            field=models.IntegerField(db_default=0),
        ),
        migrations.AddField(
            model_name="diecoderulerevision",
            name="golden_source_sha256",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="dietrackerentry",
            name="formula_built",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dietrackerentry",
            name="register_material",
            field=models.CharField(
                blank=True,
                choices=[("WOOD", "Wood (code segment 01)"), ("METAL", "Metal (code segment 02)")],
                max_length=8,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="dietrackerentry",
            name="register_name_key",
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name="dietrackerentry",
            name="register_product_no",
            field=models.CharField(blank=True, max_length=4, null=True),
        ),
        migrations.AddField(
            model_name="dietrackerentry",
            name="source_row_no",
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="diecoderulerevision",
            index=models.Index(fields=["golden_batch"], name="ix_edcr_golden_batch"),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(
                fields=["import_batch", "register_product_no", "source_row_no"], name="ix_edte_register"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["ACTIVE", "RETIRED"]), _negated=True),
                    models.Q(("activated_at__isnull", True), ("status", "RETIRED")),
                    models.Q(
                        ("activated_at__isnull", False),
                        ("activated_by__isnull", False),
                        ("created_by__isnull", False),
                        ("golden_batch__isnull", False),
                        ("golden_checked_at__isnull", False),
                        ("golden_matched", models.F("golden_total")),
                        ("golden_skipped", 0),
                        ("golden_source_sha256", models.F("source_workbook_sha256")),
                        ("golden_source_sha256__isnull", False),
                        ("golden_total__gt", 0),
                        models.Q(("activated_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_rule_activation",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("golden_batch__isnull", True), ("golden_source_sha256__isnull", True)),
                    models.Q(
                        ("golden_batch__isnull", False),
                        ("golden_checked_at__isnull", False),
                        ("golden_source_sha256__isnull", False),
                        ("golden_source_sha256__regex", "^[0-9a-f]{64}$"),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_rule_golden_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("golden_formula_rows__gte", 0),
                    ("golden_invalid_code_rows__gte", 0),
                    ("golden_invalid_code_rows__lte", models.F("golden_formula_rows")),
                    ("golden_skipped__gte", 0),
                ),
                name="ck_engineering_die_rule_golden_counts",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_row_no__isnull", True), ("source_row_no__gte", 1), _connector="OR"
                ),
                name="ck_engineering_tracker_row_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("formula_built__isnull", True),
                        ("register_material__isnull", True),
                        ("register_name_key__isnull", True),
                        ("register_product_no__isnull", True),
                    ),
                    models.Q(
                        ("formula_built__isnull", False),
                        ("source_kind", "CODE_REGISTER"),
                        ("source_row_no__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_register_keys",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("register_product_no__isnull", True),
                    ("register_product_no__regex", "^[0-9]{4}$"),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_register_product",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("register_material__isnull", True),
                    ("register_material__in", ["WOOD", "METAL"]),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_register_material",
            ),
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunPython(seed_job, unseed_job),
    ]
