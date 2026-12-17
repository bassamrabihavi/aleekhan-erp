"""PHASE_04 / 04.6 Integration (reversible): the BOM column-map table and the two PHASE_04 sources enabled.

Decisions applied (APPROVED by the employer 2026-12-17, DECISION_LOG):

* DEC-076 (a): read-only import of the Rahkaran item list by the system operator -> ``rahkaran_item_list_xlsx``
  is **enabled** (receive / stage / validate / apply by ``material.rahkaran_import``; the apply policy is in
  code, ``integration.imports.SOURCE_APPLY_POLICIES``). Nothing is ever written to Rahkaran (READ_ONLY CHECK).
* DEC-031 (a): legacy BOM columns are mapped only after engineering confirms the column map on a dry run ->
  ``legacy_bom_xlsx`` is **enabled for the dry run only** (receive / stage / validate); applying stays
  ``RULE_NOT_APPROVED`` (no apply policy is registered for it, and ``applyBomImport`` stays closed).

Job type ``bom_import_dry_run`` (page 36 / ``job_status``) is seeded for the dry-run reader.

Schema: ``engineering_bom_import_column_map`` (one proposed map per legacy BOM import + engineering's decision).
Named CHECKs / UNIQUE / indexes are in the CreateModel options; the FK constraints get the ``fk_`` names of the
0040 convention (frozen helpers of 0040 / 0031). Triggers (generic functions of 0002 / 0008 / 0031): row version
+ ``updated_at``, no DELETE, lifecycle PROPOSED -> CONFIRMED | REJECTED, terminal decisions frozen, the proposal
itself (map, fingerprint, batch, import, reader) immutable.

Reverse: refused (``PHASE04_ROLLBACK_REFUSED``) while a column map exists - dropping the table would lose an
engineering decision - or while a job run of type ``bom_import_dry_run`` exists (REV-0461: the runs are the
operator's dry-run history on page 36; a reverse never deletes them silently). Otherwise both sources are
disabled again (their batches, staging rows, conflicts and imported material items are kept: disabling never
deletes), the job type ``bom_import_dry_run`` (without runs) is removed and the table is dropped.
Frozen data: no application code imported (only the frozen helpers of migrations 0031 / 0040).
"""

import uuid
from importlib import import_module
from typing import Any

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
TABLE = "engineering_bom_import_column_map"
SOURCES = ("rahkaran_item_list_xlsx", "legacy_bom_xlsx")
JOB_TYPE = "bom_import_dry_run"
JOB_NAME_FA = "خواندن آزمایشی فایل BOM قدیمی و پیشنهاد نگاشت ستون (فقط خواندنی، DEC-031)"

_TRIGGERS = (
    ("trg_{t}_touch", "BEFORE UPDATE", "platform_touch_row()"),
    ("trg_{t}_no_delete", "BEFORE DELETE", "platform_reject_mutation()"),
    (
        "trg_{t}_a_terminal",
        "BEFORE UPDATE",
        "platform_reject_terminal_update('status', 'CONFIRMED', 'REJECTED')",
    ),
    (
        "trg_{t}_b_immutable",
        "BEFORE UPDATE",
        "platform_immutable_columns('id', 'bom_import_id', 'import_batch_id', 'reader_version', "
        "'header_fingerprint', 'proposed_map', 'created_by_id')",
    ),
    (
        "trg_{t}_c_lifecycle",
        "BEFORE INSERT OR UPDATE",
        "phase03_state_guard('status', '>PROPOSED', 'PROPOSED>CONFIRMED', 'PROPOSED>REJECTED')",
    ),
)
TRIGGERS_SQL = "\n".join(
    f"CREATE TRIGGER {n.format(t=TABLE)} {w} ON public.{TABLE} FOR EACH ROW EXECUTE FUNCTION {c};"
    for n, w, c in _TRIGGERS
)
TRIGGERS_REVERSE_SQL = "\n".join(
    f"DROP TRIGGER IF EXISTS {n.format(t=TABLE)} ON public.{TABLE};" for n, *_ in _TRIGGERS
)


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """Django's FK constraint names -> ``fk_<table>__<column>`` (the old name kept in a comment).

    CreateModel defers its FK constraints to the end of the migration; they are created first here (the
    pending statements of this schema editor, run once and removed from the queue)."""
    pending = [sql for sql in schema_editor.deferred_sql if f'"{TABLE}"' in str(sql)]
    for sql in pending:
        schema_editor.execute(sql)
        schema_editor.deferred_sql.remove(sql)
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")) or contype != "f":
                continue
            new = G40._conventional("fk", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(new)}"
            )
            comment = G40._lit(G40.COMMENT_PREFIX + conname)
            cur.execute(f"COMMENT ON CONSTRAINT {G40._q(new)} ON public.{G40._q(table)} IS {comment}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(G40.COMMENT_PREFIX):
                old = comment.removeprefix(G40.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G40._q(conname)} ON public.{G40._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(old)}"
                )


def enable_sources(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    source = apps.get_model("platform_core", "IntegrationSource")
    source.objects.using(db).filter(code__in=SOURCES).update(is_enabled=True)
    job_definition = apps.get_model("platform_core", "JobDefinition")
    job_definition.objects.using(db).get_or_create(
        job_type=JOB_TYPE, defaults={"name_fa": JOB_NAME_FA, "cancellable": False, "protected": False}
    )


def disable_sources(apps: Any, schema_editor: Any) -> None:
    """First step of the reverse: refused while an engineering decision (column map) or a dry-run job run
    exists (REV-0461: never delete the operator's job history silently)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{TABLE})")  # noqa: S608 - fixed table name
        if cur.fetchone()[0]:
            raise RuntimeError(
                f"PHASE04_ROLLBACK_REFUSED: rows exist in {TABLE} (reversing 0045 would drop them)"
            )
        cur.execute("SELECT EXISTS (SELECT 1 FROM public.platform_job_run WHERE job_type = %s)", [JOB_TYPE])
        if cur.fetchone()[0]:
            raise RuntimeError(
                f"PHASE04_ROLLBACK_REFUSED: platform_job_run rows of job type {JOB_TYPE} exist "
                "(reversing 0045 would delete them)"
            )
    source = apps.get_model("platform_core", "IntegrationSource")
    source.objects.using(schema_editor.connection.alias).filter(code__in=SOURCES).update(is_enabled=False)
    # no run references the job type any more (checked above): only the definition goes
    schema_editor.execute("DELETE FROM platform_job_definition WHERE job_type = %s", [JOB_TYPE])


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0044_package_release_pins"),
    ]

    operations = [
        migrations.CreateModel(
            name="BomImportColumnMap",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("reader_version", models.CharField(max_length=32)),
                ("header_fingerprint", models.CharField(max_length=64)),
                ("proposed_map", models.JSONField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed by the dry-run reader"),
                            (
                                "CONFIRMED",
                                "Confirmed by engineering (apply still closed, DEC-031 (a))",
                            ),
                            ("REJECTED", "Rejected by engineering"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                (
                    "bom_import",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomimport",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "import_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_bom_import_column_map",
                "indexes": [
                    models.Index(fields=["import_batch"], name="ix_ebicm_batch"),
                    models.Index(fields=["status"], name="ix_ebicm_status"),
                    models.Index(fields=["decided_by"], name="ix_ebicm_decided_by"),
                    models.Index(fields=["created_by"], name="ix_ebicm_created_by"),
                    models.Index(fields=["updated_by"], name="ix_ebicm_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("bom_import",),
                        name="uq_engineering_bom_import_column_map_import",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reader_version", ""), _negated=True),
                            (
                                "reader_version",
                                django.db.models.functions.text.Trim("reader_version"),
                            ),
                        ),
                        name="ck_engineering_bom_import_column_map_reader",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("header_fingerprint__regex", "^[0-9a-f]{64}$")),
                        name="ck_engineering_bom_import_column_map_fingerprint",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("proposed_map__has_key", "sheets")),
                        name="ck_engineering_bom_import_column_map_shape",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "CONFIRMED", "REJECTED"])),
                        name="ck_engineering_bom_import_column_map_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "PROPOSED"),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("decision_reason", ""),
                            ),
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"),
                                    3,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_engineering_bom_import_column_map_decision",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_engineering_bom_import_column_map_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(TRIGGERS_SQL, reverse_sql=TRIGGERS_REVERSE_SQL),
        migrations.RunPython(enable_sources, disable_sources),
    ]
