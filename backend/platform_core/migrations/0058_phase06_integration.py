"""PHASE_06 / 06.6 Integration (reversible): the warehouse consumer's input-signal staging and the input-need
queue of the warehouse's open work (``platform_core/warehouse/integration_models.py``).

* ``warehouse_input_signal`` - append-only staging of the upstream events Warehouse consumes (consumer
  ``warehouse.material_inputs``: PHASE_02 order / serial changes and cancellations, PHASE_04 package release /
  supersede, unit conversion approve / retire, material lifecycle, PHASE_05 schedule commit and program
  versions). UNIQUE (source event, delivery).
* ``warehouse_input_need`` - OPEN -> RESOLVED | DISMISSED, one OPEN need per (reason, target) (partial UNIQUE,
  NULLS NOT DISTINCT); terminal rows frozen; never deleted.

Every PK / FK (PROTECT) / UNIQUE / CHECK / index is declared in the CreateModel ``options`` (no separate
AddIndex / AddConstraint, the backward migration stays linear). FK constraints get the ``fk_`` names of the 0040
convention (frozen helpers of 0040). Triggers use the generic functions of 0002 / 0008 / 0031 (row version +
``updated_at``, no DELETE, append-only, terminal, immutable columns, lifecycle). No seed: no permission (the API
re-uses ``warehouse.stock.read`` / ``warehouse.reservation.confirm`` of matrix v6.0), no job type, no factory
value.

Reverse: refused (``PHASE06_INTEGRATION_ROLLBACK_REFUSED``) while a row exists in either table (a signal or an
input need is a warehouse record; a reverse never deletes it silently). Otherwise triggers, FK names and tables
go. Frozen data: no application code imported (only the frozen helpers of migration 0040).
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
TABLES = ("warehouse_input_signal", "warehouse_input_need")

_TRIGGERS = (
    (
        "trg_warehouse_input_signal_append_only",
        "warehouse_input_signal",
        "BEFORE UPDATE OR DELETE",
        "platform_reject_mutation()",
    ),
    ("trg_warehouse_input_need_touch", "warehouse_input_need", "BEFORE UPDATE", "platform_touch_row()"),
    (
        "trg_warehouse_input_need_no_delete",
        "warehouse_input_need",
        "BEFORE DELETE",
        "platform_reject_mutation()",
    ),
    (
        "trg_warehouse_input_need_a_terminal",
        "warehouse_input_need",
        "BEFORE UPDATE",
        "platform_reject_terminal_update('status', 'RESOLVED', 'DISMISSED')",
    ),
    (
        "trg_warehouse_input_need_b_immutable",
        "warehouse_input_need",
        "BEFORE UPDATE",
        "platform_immutable_columns('id', 'signal_id', 'reason', 'target_type', 'separation_id', "
        "'gap_case_id', 'serial_id', 'created_at')",
    ),
    (
        "trg_warehouse_input_need_c_lifecycle",
        "warehouse_input_need",
        "BEFORE INSERT OR UPDATE",
        "phase03_state_guard('status', '>OPEN', 'OPEN>RESOLVED', 'OPEN>DISMISSED')",
    ),
)
TRIGGERS_SQL = "\n".join(
    f"CREATE TRIGGER {n} {w} ON public.{t} FOR EACH ROW EXECUTE FUNCTION {c};" for n, t, w, c in _TRIGGERS
)
TRIGGERS_REVERSE_SQL = "\n".join(
    f"DROP TRIGGER IF EXISTS {n} ON public.{t};" for n, t, *_ in reversed(_TRIGGERS)
)


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """Django's FK constraint names -> ``fk_<table>__<column>`` (the old name kept in a comment).

    CreateModel defers its FK constraints to the end of the migration; they are created first here (the
    pending statements of this schema editor, run once and removed from the queue)."""
    pending = [sql for sql in schema_editor.deferred_sql if any(f'"{t}"' in str(sql) for t in TABLES)]
    for sql in pending:
        schema_editor.execute(sql)
        schema_editor.deferred_sql.remove(sql)
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [list(TABLES)])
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
        cur.execute(G40.CONSTRAINTS_SQL, [list(TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(G40.COMMENT_PREFIX):
                old = comment.removeprefix(G40.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G40._q(conname)} ON public.{G40._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(old)}"
                )


def refuse_reverse_with_rows(apps: Any, schema_editor: Any) -> None:
    """First step of the reverse: never drop a warehouse input signal or input need silently."""
    with schema_editor.connection.cursor() as cur:
        for table in TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                raise RuntimeError(
                    f"PHASE06_INTEGRATION_ROLLBACK_REFUSED: rows exist in {table} (reversing 0058 would drop them)"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0057_phase06_count_entry_mark"),
    ]

    operations = [
        migrations.CreateModel(
            name="WarehouseInputSignal",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("source_event_id", models.UUIDField()),
                (
                    "delivery",
                    models.CharField(
                        choices=[
                            ("PROCESSED", "Processed by the warehouse consumer"),
                            (
                                "DEAD_LETTERED",
                                "Lost to a dead letter (compensation hook)",
                            ),
                        ],
                        max_length=14,
                    ),
                ),
                ("event_type", models.CharField(max_length=150)),
                ("aggregate_type", models.CharField(max_length=100)),
                ("aggregate_id", models.CharField(max_length=64)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            (
                                "ORDER_RELEASED",
                                "Order released to planning (new demand)",
                            ),
                            (
                                "ORDER_CHANGED",
                                "Approved order change applied / serial snapshot added",
                            ),
                            ("ORDER_CANCELLED", "Order cancelled"),
                            ("SERIAL_CANCELLED", "Serial cancelled with its line"),
                            (
                                "PACKAGE_RELEASED",
                                "Technical package released (BOM of a style revision)",
                            ),
                            (
                                "PACKAGE_SUPERSEDED",
                                "Released technical package superseded",
                            ),
                            ("CONVERSION_APPROVED", "Unit conversion factor approved"),
                            ("CONVERSION_RETIRED", "Unit conversion factor retired"),
                            ("MATERIAL_STATUS", "Material master item lifecycle step"),
                            (
                                "SCHEDULE_COMMITTED",
                                "A schedule version was committed (planning)",
                            ),
                            (
                                "PROGRAM_VERSION",
                                "Planning program version approved / superseded (forecast demand)",
                            ),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "scope",
                    models.CharField(
                        choices=[
                            ("SERIALS", "Named serials"),
                            ("GLOBAL", "Not serial-specific"),
                        ],
                        max_length=8,
                    ),
                ),
                ("serial_ids", models.JSONField(default=list)),
                ("occurred_at", models.DateTimeField()),
                (
                    "received_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
            ],
            options={
                "db_table": "warehouse_input_signal",
                "indexes": [
                    models.Index(fields=["received_at"], name="ix_whisg_received"),
                    models.Index(fields=["kind", "received_at"], name="ix_whisg_kind"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("source_event_id", "delivery"),
                        name="uq_warehouse_input_signal_event",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("delivery__in", ["PROCESSED", "DEAD_LETTERED"])),
                        name="ck_warehouse_input_signal_delivery",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "ORDER_RELEASED",
                                    "ORDER_CHANGED",
                                    "ORDER_CANCELLED",
                                    "SERIAL_CANCELLED",
                                    "PACKAGE_RELEASED",
                                    "PACKAGE_SUPERSEDED",
                                    "CONVERSION_APPROVED",
                                    "CONVERSION_RETIRED",
                                    "MATERIAL_STATUS",
                                    "SCHEDULE_COMMITTED",
                                    "PROGRAM_VERSION",
                                ],
                            )
                        ),
                        name="ck_warehouse_input_signal_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("scope__in", ["SERIALS", "GLOBAL"])),
                        name="ck_warehouse_input_signal_scope",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "event_type__regex",
                                "^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_-]*)+$",
                            )
                        ),
                        name="ck_warehouse_input_signal_event_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("serial_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_warehouse_input_signal_serials",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("scope", "GLOBAL"), _negated=True),
                            ("serial_ids", []),
                            _connector="OR",
                        ),
                        name="ck_warehouse_input_signal_global_no_serial",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WarehouseInputNeed",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("SERIAL_CANCELLED", "Serial cancelled"),
                            ("ORDER_CANCELLED", "Order cancelled"),
                            ("ORDER_CHANGED", "Order changed"),
                            (
                                "PACKAGE_SUPERSEDED",
                                "Technical package superseded by a release with another BOM",
                            ),
                            (
                                "CONVERSION_RETIRED",
                                "Unit conversion used by an open line retired",
                            ),
                            (
                                "INPUT_DELIVERY_FAILED",
                                "An input event was lost to a dead letter",
                            ),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "target_type",
                    models.CharField(
                        choices=[
                            ("SEPARATION", "An OPEN separation"),
                            ("GAP_CASE", "A not-closed GAP case"),
                            ("GLOBAL", "No single record (lost input)"),
                        ],
                        max_length=12,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("RESOLVED", "Resolved"),
                            ("DISMISSED", "Dismissed"),
                        ],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                ("resolution_note", models.TextField(blank=True, db_default="")),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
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
                    "gap_case",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.gapcase",
                    ),
                ),
                (
                    "resolved_by",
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
                    "separation",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separation",
                    ),
                ),
                (
                    "serial",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "signal",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouseinputsignal",
                    ),
                ),
            ],
            options={
                "db_table": "warehouse_input_need",
                "indexes": [
                    models.Index(fields=["status", "created_at"], name="ix_whind_status"),
                    models.Index(fields=["signal"], name="ix_whind_signal"),
                    models.Index(fields=["separation"], name="ix_whind_separation"),
                    models.Index(fields=["gap_case"], name="ix_whind_gap_case"),
                    models.Index(fields=["serial"], name="ix_whind_serial"),
                    models.Index(fields=["resolved_by"], name="ix_whind_resolved_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "OPEN")),
                        fields=("reason", "target_type", "separation", "gap_case"),
                        name="uq_warehouse_input_need_open",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "reason__in",
                                [
                                    "SERIAL_CANCELLED",
                                    "ORDER_CANCELLED",
                                    "ORDER_CHANGED",
                                    "PACKAGE_SUPERSEDED",
                                    "CONVERSION_RETIRED",
                                    "INPUT_DELIVERY_FAILED",
                                ],
                            )
                        ),
                        name="ck_warehouse_input_need_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("target_type__in", ["SEPARATION", "GAP_CASE", "GLOBAL"])),
                        name="ck_warehouse_input_need_target_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "RESOLVED", "DISMISSED"])),
                        name="ck_warehouse_input_need_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("target_type", "SEPARATION"),
                                ("gap_case__isnull", True),
                                ("separation__isnull", False),
                            ),
                            models.Q(
                                ("target_type", "GAP_CASE"),
                                ("gap_case__isnull", False),
                                ("separation__isnull", True),
                            ),
                            models.Q(
                                ("target_type", "GLOBAL"),
                                ("gap_case__isnull", True),
                                ("separation__isnull", True),
                                ("serial__isnull", True),
                                ("reason", "INPUT_DELIVERY_FAILED"),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_input_need_target",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "OPEN"),
                                ("resolved_at__isnull", True),
                                ("resolved_by__isnull", True),
                                ("resolution_note", ""),
                            ),
                            models.Q(
                                models.Q(("status", "OPEN"), _negated=True),
                                ("resolved_at__isnull", False),
                                ("resolved_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("resolution_note"),
                                    3,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_input_need_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_input_need_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(TRIGGERS_SQL, reverse_sql=TRIGGERS_REVERSE_SQL),
        migrations.RunPython(migrations.RunPython.noop, refuse_reverse_with_rows),
    ]
