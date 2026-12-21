"""PHASE_05 / 05.6 Integration (reversible): the planning consumer's input-signal staging and the repair-need
queue of the committed schedule (``platform_core/planning/integration_models.py``).

* ``planning_input_signal`` - append-only staging of the upstream events Planning consumes (consumer
  ``planning.input_freshness``: PHASE_02 order / serial changes and cancellations, PHASE_03 tool availability /
  tool revisions / supplier promises, PHASE_04 package release / supersede and time-standard publish /
  supersede / revalidation). UNIQUE (source event, delivery).
* ``planning_repair_need`` - OPEN -> RESOLVED | DISMISSED, one OPEN need per (version, reason, serial)
  (partial UNIQUE, NULLS NOT DISTINCT); terminal rows frozen; never deleted.

Every PK / FK (PROTECT) / UNIQUE / CHECK / index is declared in the CreateModel ``options`` (no separate
AddIndex / AddConstraint, the backward migration stays linear). FK constraints get the ``fk_`` names of the 0040
convention (frozen helpers of 0040). Triggers use the generic functions of 0002 / 0008 / 0031 (row version +
``updated_at``, no DELETE, append-only, terminal, immutable columns, lifecycle). No seed: no job type (the solver
job type ``capacity_solve`` exists since 0048), no permission (the API re-uses ``planning.schedule.read`` /
``planning.scenario.manage`` of matrix v5.0), no factory value.

Reverse: refused (``PHASE05_INTEGRATION_ROLLBACK_REFUSED``) while a row exists in either table (a signal or a
repair need is a planning record; a reverse never deletes it silently). Otherwise triggers, FK names and tables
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
TABLES = ("planning_input_signal", "planning_repair_need")

_TRIGGERS = (
    (
        "trg_planning_input_signal_append_only",
        "planning_input_signal",
        "BEFORE UPDATE OR DELETE",
        "platform_reject_mutation()",
    ),
    ("trg_planning_repair_need_touch", "planning_repair_need", "BEFORE UPDATE", "platform_touch_row()"),
    (
        "trg_planning_repair_need_no_delete",
        "planning_repair_need",
        "BEFORE DELETE",
        "platform_reject_mutation()",
    ),
    (
        "trg_planning_repair_need_a_terminal",
        "planning_repair_need",
        "BEFORE UPDATE",
        "platform_reject_terminal_update('status', 'RESOLVED', 'DISMISSED')",
    ),
    (
        "trg_planning_repair_need_b_immutable",
        "planning_repair_need",
        "BEFORE UPDATE",
        "platform_immutable_columns('id', 'schedule_version_id', 'signal_id', 'serial_id', 'reason', "
        "'carried_from_id', 'created_at')",
    ),
    (
        "trg_planning_repair_need_c_lifecycle",
        "planning_repair_need",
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
    """First step of the reverse: never drop a planning signal or repair need silently."""
    with schema_editor.connection.cursor() as cur:
        for table in TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                raise RuntimeError(
                    f"PHASE05_INTEGRATION_ROLLBACK_REFUSED: rows exist in {table} (reversing 0050 would drop them)"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0049_dec084_matrix_v50"),
    ]

    operations = [
        migrations.CreateModel(
            name="PlanningInputSignal",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("source_event_id", models.UUIDField()),
                (
                    "delivery",
                    models.CharField(
                        choices=[
                            ("PROCESSED", "Processed by the planning consumer"),
                            ("DEAD_LETTERED", "Lost to a dead letter (compensation hook)"),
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
                            ("ORDER_RELEASED", "Order released to planning (new firm demand)"),
                            ("ORDER_CHANGED", "Approved order change applied / serial snapshot added"),
                            ("ORDER_CANCELLED", "Order cancelled"),
                            ("SERIAL_CANCELLED", "Serial cancelled with its line"),
                            ("PACKAGE_RELEASED", "Technical package released"),
                            ("PACKAGE_SUPERSEDED", "Released technical package superseded"),
                            ("STANDARD_PUBLISHED", "Time standard published"),
                            ("STANDARD_SUPERSEDED", "Published time standard superseded"),
                            ("STANDARD_REVALIDATION", "Time standard flagged for revalidation"),
                            ("TOOL_AVAILABILITY", "Tool copy received / moved (toolroom)"),
                            ("TOOL_REVISION", "Die / jig / cliche revision approved or superseded"),
                            ("TOOL_PROMISE", "Supplier promise for a tool in fabrication"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "scope",
                    models.CharField(
                        choices=[
                            ("SERIALS", "Named serials"),
                            ("GLOBAL", "Any run may be affected (not serial-specific)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("serial_ids", models.JSONField(default=list)),
                ("committed_impact", models.BooleanField(db_default=False)),
                ("occurred_at", models.DateTimeField()),
                ("received_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "schedule_version",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_input_signal",
                "indexes": [
                    models.Index(fields=["received_at"], name="ix_pisg_received"),
                    models.Index(fields=["schedule_version", "received_at"], name="ix_pisg_schedule"),
                    models.Index(fields=["kind", "received_at"], name="ix_pisg_kind"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("source_event_id", "delivery"), name="uq_planning_input_signal_event"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("delivery__in", ["PROCESSED", "DEAD_LETTERED"])),
                        name="ck_planning_input_signal_delivery",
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
                                    "STANDARD_PUBLISHED",
                                    "STANDARD_SUPERSEDED",
                                    "STANDARD_REVALIDATION",
                                    "TOOL_AVAILABILITY",
                                    "TOOL_REVISION",
                                    "TOOL_PROMISE",
                                ],
                            )
                        ),
                        name="ck_planning_input_signal_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("scope__in", ["SERIALS", "GLOBAL"])),
                        name="ck_planning_input_signal_scope",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("event_type__regex", "^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_-]*)+$")),
                        name="ck_planning_input_signal_event_type",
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
                        name="ck_planning_input_signal_serials",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("scope", "GLOBAL"), _negated=True), ("serial_ids", []), _connector="OR"
                        ),
                        name="ck_planning_input_signal_global_no_serial",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("committed_impact", False), ("schedule_version__isnull", False), _connector="OR"
                        ),
                        name="ck_planning_input_signal_impact_version",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PlanningRepairNeed",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("SERIAL_CANCELLED", "Serial cancelled"),
                            ("ORDER_CANCELLED", "Order cancelled"),
                            ("ORDER_CHANGED", "Order changed"),
                            ("PACKAGE_SUPERSEDED", "Technical package superseded"),
                            ("STANDARD_SUPERSEDED", "Time standard superseded"),
                            ("STANDARD_REVALIDATION", "Time standard flagged for revalidation"),
                            ("INPUT_DELIVERY_FAILED", "An input event was lost to a dead letter"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "Open"), ("RESOLVED", "Resolved"), ("DISMISSED", "Dismissed")],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                (
                    "resolution",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("DECIDED", "Resolved by a planner (reason recorded)"),
                            (
                                "VERSION_SUPERSEDED",
                                "Its schedule version was superseded (carried over if it applies)",
                            ),
                        ],
                        max_length=20,
                        null=True,
                    ),
                ),
                ("resolution_note", models.TextField(blank=True, db_default="")),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "carried_from",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.planningrepairneed",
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
                    "schedule_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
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
                        to="platform_core.planninginputsignal",
                    ),
                ),
            ],
            options={
                "db_table": "planning_repair_need",
                "indexes": [
                    models.Index(fields=["schedule_version", "status"], name="ix_prpn_schedule"),
                    models.Index(fields=["signal"], name="ix_prpn_signal"),
                    models.Index(fields=["serial"], name="ix_prpn_serial"),
                    models.Index(fields=["carried_from"], name="ix_prpn_carried_from"),
                    models.Index(fields=["resolved_by"], name="ix_prpn_resolved_by"),
                    models.Index(fields=["status", "created_at"], name="ix_prpn_status"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "OPEN")),
                        fields=("schedule_version", "reason", "serial"),
                        name="uq_planning_repair_need_open",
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
                                    "STANDARD_SUPERSEDED",
                                    "STANDARD_REVALIDATION",
                                    "INPUT_DELIVERY_FAILED",
                                ],
                            )
                        ),
                        name="ck_planning_repair_need_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "RESOLVED", "DISMISSED"])),
                        name="ck_planning_repair_need_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("resolution__isnull", True),
                            ("resolution__in", ["DECIDED", "VERSION_SUPERSEDED"]),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_resolution_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "OPEN"),
                                ("resolution__isnull", True),
                                ("resolved_at__isnull", True),
                                ("resolved_by__isnull", True),
                                ("resolution_note", ""),
                            ),
                            models.Q(
                                models.Q(("status", "OPEN"), _negated=True),
                                ("resolution__isnull", False),
                                ("resolved_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("resolution", "DECIDED"), _negated=True),
                            models.Q(
                                ("resolved_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("resolution_note"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DISMISSED"), _negated=True),
                            ("resolution", "DECIDED"),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_dismissed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("resolution", "VERSION_SUPERSEDED"), _negated=True),
                            models.Q(("resolved_by__isnull", True), ("status", "RESOLVED")),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("carried_from__isnull", True),
                            models.Q(("carried_from", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_planning_repair_need_not_self",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_repair_need_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(TRIGGERS_SQL, reverse_sql=TRIGGERS_REVERSE_SQL),
        migrations.RunPython(migrations.RunPython.noop, refuse_reverse_with_rows),
    ]
