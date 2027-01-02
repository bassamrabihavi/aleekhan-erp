"""PHASE_10 / 10.3o: an estimate may take a time from a style time group (signed DEC-011 item 6, DEC-167; migration 0064).
Until now the database refused a standard of another style "until its rule exists" (1002). TEMPORARY NUMBER, see 1001.

``costing_estimate_line`` gets two nullable columns:

* ``opc_operation``: the operation of the estimate that a time line is for. Needed because a standard of another style
  names its own operation, and because two operations may take their time from the same standard. Also set when no
  usable standard exists. NULL = no time line, or written before this migration.
* ``style_time_group``: the approved group that lets the standard of another style stand in; NULL = own standard.

The guard of a line (1002) accepts such a standard only with an APPROVED group that holds both styles, and only for an
operation with the same operation code; who may stand in for whom beyond that is decided by the engine
(``engineering/time_groups``). The guard of the estimate asks the new column which operations are covered. One line per
component and operation; lines without an operation keep the rule of 1001.

Forward: changes no row. Reverse: **refused** (``PHASE10_GROUP_TIME_ROLLBACK_REFUSED``) while a line names a group: without
it nothing says why the time of another style was used. Otherwise the two guards are those of 1002, byte for byte.
Frozen: no application code is imported (only 1002 and helpers of 0040).
"""

from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q

M1002 = import_module("platform_core.migrations.1002_phase10_db_guards")
G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
TABLE = "costing_estimate_line"

OLD_SOURCE = """            -- equivalence_scope is not read: a standard of another style is refused until its rule exists
            SELECT s.revision_no INTO src_no
              FROM public.engineering_time_standard s JOIN public.engineering_opc_operation o ON o.id = s.opc_operation_id
             WHERE s.id = NEW.source_id AND s.status IN ('PUBLISHED', 'SUPERSEDED')
               AND s.style_revision_id = e.style_revision_id AND o.opc_revision_id = e.opc_revision_id;
"""
NEW_SOURCE = """            SELECT s.revision_no INTO src_no
              FROM public.engineering_time_standard s JOIN public.engineering_opc_operation o ON o.id = s.opc_operation_id
             WHERE s.id = NEW.source_id AND (
                   (NEW.style_time_group_id IS NULL AND s.status IN ('PUBLISHED', 'SUPERSEDED')
                    AND s.style_revision_id = e.style_revision_id AND o.opc_revision_id = e.opc_revision_id
                    AND coalesce(NEW.opc_operation_id, o.id) = o.id)
                   -- of another style, through an approved group of both styles (DEC-011 item 6)
                OR (NEW.style_time_group_id IS NOT NULL AND s.status = 'PUBLISHED'
                    AND s.style_revision_id <> e.style_revision_id AND EXISTS (
                        SELECT 1 FROM public.engineering_style_time_group g
                          JOIN public.engineering_style_time_group_member a ON a.group_id = g.id
                          JOIN public.identity_style_revision ar ON ar.style_id = a.style_id AND ar.id = e.style_revision_id
                          JOIN public.engineering_style_time_group_member b ON b.group_id = g.id
                          JOIN public.identity_style_revision br ON br.style_id = b.style_id AND br.id = s.style_revision_id
                          JOIN public.engineering_opc_operation t ON t.id = NEW.opc_operation_id
                          JOIN public.engineering_operation_template tt ON tt.id = t.template_id
                          JOIN public.engineering_operation_template st ON st.id = o.template_id
                         WHERE g.id = NEW.style_time_group_id AND g.status = 'APPROVED'
                           AND tt.operation_code = st.operation_code)));
"""
OLD_RATE = "    IF NEW.rate_revision_id IS NOT NULL THEN\n"
OPERATION = """    IF NEW.opc_operation_id IS NOT NULL AND NOT EXISTS (
           SELECT 1 FROM public.engineering_opc_operation
            WHERE id = NEW.opc_operation_id AND opc_revision_id = e.opc_revision_id) THEN
        RAISE EXCEPTION 'ck_costing_estimate_line_operation_of_opc: the operation belongs to the OPC revision of the estimate'
            USING ERRCODE = 'check_violation';
    END IF;
"""
OLD_COVER = "JOIN public.engineering_opc_operation c ON c.id = s.opc_operation_id\n"
NEW_COVER = (
    "JOIN public.engineering_opc_operation c ON c.id = coalesce(l.opc_operation_id, s.opc_operation_id)\n"
)


def _of_1002(name: str) -> str:
    """The function as 1002 wrote it."""
    sql = str(M1002.FUNCTIONS_SQL)
    start = sql.index(f"CREATE FUNCTION {name}(")
    return (
        sql[start : sql.index("\n$fn$;", start)].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        + "\n$fn$;\n"
    )


def _with(sql: str, *changes: tuple[str, str]) -> str:
    for old, new in changes:
        assert sql.count(old) == 1, old
        sql = sql.replace(old, new)
    return sql


LINE, ESTIMATE = _of_1002("phase10_estimate_line_guard"), _of_1002("phase10_estimate_guard")
FORWARD_SQL = _with(LINE, (OLD_SOURCE, NEW_SOURCE), (OLD_RATE, OPERATION + OLD_RATE)) + _with(
    ESTIMATE, (OLD_COVER, NEW_COVER)
)
REVERSE_SQL = LINE + ESTIMATE


def name_foreign_keys(apps: Any, schema_editor: Any) -> None:
    """``fk_<table>__<column>``, as 1012."""
    for sql in [s for s in schema_editor.deferred_sql if f'"{TABLE}"' in str(s)]:
        schema_editor.execute(sql)
        schema_editor.deferred_sql.remove(sql)
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if contype == "f" and not conname.startswith("fk_"):
                new = G40._conventional("fk", table, list(cols))
                cur.execute(
                    f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(new)}"
                )


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of the reverse."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM public.costing_estimate_line WHERE style_time_group_id IS NOT NULL)"
        )
        if cur.fetchone()[0]:
            raise RuntimeError(
                "PHASE10_GROUP_TIME_ROLLBACK_REFUSED: estimates use the time of a style group; without the group nothing "
                "says why"
            )


def _fk(to: str) -> Any:
    return models.ForeignKey(
        blank=True,
        db_index=False,
        null=True,
        on_delete=django.db.models.deletion.PROTECT,
        related_name="+",
        to=f"platform_core.{to}",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1013_phase10_hr_deputy"),
    ]

    operations = [
        migrations.AddField("estimateline", "opc_operation", _fk("opcoperation")),
        migrations.AddField("estimateline", "style_time_group", _fk("styletimegroup")),
        migrations.RunPython(name_foreign_keys, migrations.RunPython.noop),
        migrations.RemoveConstraint("estimateline", "uq_costing_estimate_line_source"),
        migrations.AddConstraint(
            "estimateline",
            models.UniqueConstraint(
                condition=Q(("opc_operation__isnull", True)),
                fields=("estimate", "component", "source_kind", "source_id"),
                name="uq_costing_estimate_line_source",
            ),
        ),
        migrations.AddConstraint(
            "estimateline",
            models.UniqueConstraint(
                condition=Q(("opc_operation__isnull", False)),
                fields=("estimate", "component", "opc_operation"),
                name="uq_costing_estimate_line_operation",
            ),
        ),
        migrations.AddConstraint(
            "estimateline",
            models.CheckConstraint(
                condition=Q(
                    ("opc_operation__isnull", True), ("source_kind", "TIME_STANDARD"), _connector="OR"
                )
                & Q(
                    ("style_time_group__isnull", True),
                    Q(("opc_operation__isnull", False), ("source_id__isnull", False)),
                    _connector="OR",
                ),
                name="ck_costing_estimate_line_operation",
            ),
        ),
        migrations.AddIndex(
            "estimateline", models.Index(fields=["opc_operation"], name="ix_cstline_operation")
        ),
        migrations.AddIndex(
            "estimateline", models.Index(fields=["style_time_group"], name="ix_cstline_time_group")
        ),
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunPython(migrations.RunPython.noop, refuse_while_used),
    ]
