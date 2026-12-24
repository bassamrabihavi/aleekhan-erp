"""PHASE_11: two people put an earlier version back or retire a dynamic field (temporary number, reversible).

DEC-135 (N11-3) is PROVISIONAL (DEC-068 default, 2026-12-24): the employer did not answer yet and may answer otherwise.

1. ``platform_dynamic_field_retirement``: a request (PENDING) and its decision (APPROVED, REJECTED, or WITHDRAWN by the
   person who asked). One waiting request per field; a decided row never changes; nothing is deleted.
2. ``phase11_field_retired_by_decision``: a field is retired only by its approved request, by the person who approved.
   ``phase11_retirement_carried_out`` (at commit): no approved request without its retired field.
3. ``phase11_two_people`` on three tables, **the only part that says "two people"**: a request is approved or rejected
   by neither the person who asked nor an author of the field; a restored revision (rule or layout) never starts as
   PUBLISHED, and no author of it, the person who put it back included, publishes it.
   For the way back to one person drop the three triggers of ``TWO_PEOPLE`` in a new migration (docs/engine/PHASE_11_ENGINE.md).

Reverse: refused (``PHASE11_ROLLBACK_REFUSED``) while a request exists, and also while 1103 would refuse: each migration
is a transaction of its own, so 1104 would otherwise be gone, and its guards with it, when 1103 stops the reverse.
Frozen data: no application code is imported,
only the frozen helpers of migrations 0040, 1102 and 1103.
"""

import uuid
from importlib import import_module
from typing import Any

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")
_p11 = import_module("platform_core.migrations.1102_phase11_db_guards")
_seed = import_module("platform_core.migrations.1103_phase11_seed_rollback_guard")
TABLE = "platform_dynamic_field_retirement"
EDGES = (">PENDING", "PENDING>APPROVED", "PENDING>REJECTED", "PENDING>WITHDRAWN")
IMMUTABLE = ("id", "field_id", "reason", "created_by_id", "created_at")
TWO_PEOPLE = (
    ("trg_platform_dynamic_field_retirement_h_two_people", TABLE),
    ("trg_platform_rule_revision_i_two_people", "platform_rule_revision"),
    ("trg_platform_form_layout_revision_i_two_people", "platform_form_layout_revision"),
)


def _args(*values: str) -> str:
    return ", ".join(f"'{v}'" for v in values)


FUNCTIONS_SQL = r"""
CREATE FUNCTION phase11_field_retirement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v_status text;
BEGIN
    -- the field cannot be retired next to this request: whoever comes second waits and sees the result
    SELECT status INTO v_status FROM public.platform_dynamic_field_definition WHERE id = NEW.field_id FOR SHARE;
    IF v_status IS DISTINCT FROM 'PUBLISHED' THEN
        RAISE EXCEPTION 'ck_dynamic_field_retirement_published: only a published field can be retired' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

CREATE FUNCTION phase11_field_retired_by_decision() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.platform_dynamic_field_retirement r
                    WHERE r.field_id = NEW.id AND r.status = 'APPROVED' AND r.decided_by_id = NEW.retired_by_id) THEN
        RAISE EXCEPTION 'ck_dynamic_field_retired_by_decision: a field is retired by its approved request' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;

CREATE FUNCTION phase11_retirement_carried_out() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.platform_dynamic_field_definition WHERE id = NEW.field_id AND status = 'RETIRED') THEN
        RAISE EXCEPTION 'ck_dynamic_field_retirement_carried_out: an approved request retires its field in the same transaction'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;

-- DEC-135 PROVISIONAL (DEC-068 default): two people, the owner included
CREATE FUNCTION phase11_two_people() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v_authors jsonb;
BEGIN
    IF TG_TABLE_NAME = 'platform_dynamic_field_retirement' THEN
        IF NEW.status IN ('APPROVED', 'REJECTED') THEN
            SELECT author_ids || jsonb_build_array(created_by_id::text, NEW.created_by_id::text) INTO v_authors
              FROM public.platform_dynamic_field_definition WHERE id = NEW.field_id;
            IF v_authors ? NEW.decided_by_id::text THEN
                RAISE EXCEPTION 'ck_dynamic_field_retirement_decided_by_other: neither who asked nor an author of the field decides'
                    USING ERRCODE = 'check_violation';
            END IF;
        END IF;
    ELSIF NEW.restored_from_id IS NOT NULL THEN
        IF TG_OP = 'INSERT' AND NEW.status <> 'IN_REVIEW' THEN
            RAISE EXCEPTION 'ck_%_restored_needs_review: a second person decides on a version that is put back', TG_TABLE_NAME
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.published_by_id IS NOT NULL AND NEW.author_ids ? NEW.published_by_id::text THEN
            RAISE EXCEPTION 'ck_%_published_by_other: neither who put the version back nor an author publishes it', TG_TABLE_NAME
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
"""
TRIGGERS_SQL = f"""
CREATE TRIGGER trg_{TABLE}_touch BEFORE UPDATE ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION platform_touch_row();
CREATE TRIGGER trg_{TABLE}_no_delete BEFORE DELETE ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION platform_reject_mutation();
CREATE TRIGGER trg_{TABLE}_a_terminal BEFORE UPDATE ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION platform_reject_terminal_update({_args("status", "APPROVED", "REJECTED", "WITHDRAWN")});
CREATE TRIGGER trg_{TABLE}_b_immutable BEFORE UPDATE ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION platform_immutable_columns({_args(*IMMUTABLE)});
CREATE TRIGGER trg_{TABLE}_c_lifecycle BEFORE INSERT OR UPDATE ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION phase03_state_guard({_args("status", *EDGES)});
CREATE TRIGGER trg_{TABLE}_g_guard BEFORE INSERT ON public.{TABLE}
    FOR EACH ROW EXECUTE FUNCTION phase11_field_retirement_guard();
CREATE TRIGGER trg_platform_dynamic_field_definition_h_retired BEFORE UPDATE ON public.platform_dynamic_field_definition
    FOR EACH ROW WHEN (NEW.status = 'RETIRED' AND OLD.status <> 'RETIRED')
    EXECUTE FUNCTION phase11_field_retired_by_decision();
CREATE CONSTRAINT TRIGGER trg_{TABLE}_z_carried_out AFTER INSERT OR UPDATE ON public.{TABLE}
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.status = 'APPROVED')
    EXECUTE FUNCTION phase11_retirement_carried_out();
""" + "\n".join(
    f"CREATE TRIGGER {name} BEFORE INSERT OR UPDATE ON public.{table} FOR EACH ROW EXECUTE FUNCTION phase11_two_people();"
    for name, table in TWO_PEOPLE
)
# the triggers of the new table go with it
GUARDS_REVERSE_SQL = "\n".join(
    [
        *(f"DROP TRIGGER IF EXISTS {name} ON public.{table};" for name, table in TWO_PEOPLE),
        "DROP TRIGGER IF EXISTS trg_platform_dynamic_field_definition_h_retired ON public.platform_dynamic_field_definition;",
        f"DROP TRIGGER IF EXISTS trg_{TABLE}_g_guard ON public.{TABLE};",
        f"DROP TRIGGER IF EXISTS trg_{TABLE}_z_carried_out ON public.{TABLE};",
        "DROP FUNCTION IF EXISTS phase11_two_people();",
        "DROP FUNCTION IF EXISTS phase11_field_retired_by_decision();",
        "DROP FUNCTION IF EXISTS phase11_retirement_carried_out();",
        "DROP FUNCTION IF EXISTS phase11_field_retirement_guard();",
    ]
)


def rename_constraints(apps: Any, schema_editor: Any) -> None:
    """Foreign keys get the names of the convention, as in 1102 (Django adds them at the end; here they are needed now)."""
    for statement in schema_editor.deferred_sql:
        schema_editor.execute(statement)
    schema_editor.deferred_sql.clear()
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = _p11._name("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(new)}"
            )


def nothing(apps: Any, schema_editor: Any) -> None:
    pass


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{TABLE})")  # noqa: S608 - fixed text
        if cur.fetchone()[0]:
            raise RuntimeError(
                f"PHASE11_ROLLBACK_REFUSED: PHASE_11 data exists in {TABLE} (reversing 1104 would lose it)"
            )
    _seed.refuse_while_used(apps, schema_editor)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1103_phase11_seed_rollback_guard"),
    ]

    operations = [
        migrations.CreateModel(
            name="DynamicFieldRetirement",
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
                (
                    "status",
                    models.CharField(
                        choices=[
                            (
                                "PENDING",
                                "Waiting for the second person; the field stays in use",
                            ),
                            ("APPROVED", "Approved: the field is retired"),
                            ("REJECTED", "Rejected: the field stays in use"),
                            ("WITHDRAWN", "Taken back by the person who asked"),
                        ],
                        db_default="PENDING",
                        max_length=9,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                (
                    "decision_reason",
                    models.CharField(blank=True, max_length=500, null=True),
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
                    "field",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dynamicfielddefinition",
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
                "db_table": "platform_dynamic_field_retirement",
                "indexes": [
                    models.Index(fields=["field", "-created_at"], name="ix_dfret_field"),
                    models.Index(fields=["decided_by"], name="ix_dfret_decided_by"),
                    models.Index(fields=["created_by"], name="ix_dfret_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dfret_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["PENDING", "APPROVED", "REJECTED", "WITHDRAWN"],
                            )
                        ),
                        name="ck_dynamic_field_retirement_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                        ),
                        name="ck_dynamic_field_retirement_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_dynamic_field_retirement_asker",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("decision_reason__isnull", True),
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("decision_reason__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dynamic_field_retirement_decided_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decision_reason__isnull", True),
                            models.Q(
                                models.Q(("decision_reason", ""), _negated=True),
                                (
                                    "decision_reason",
                                    django.db.models.functions.text.Trim("decision_reason"),
                                ),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"),
                                    3,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dynamic_field_retirement_decision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "PENDING"), ("decided_at__isnull", True)),
                            models.Q(
                                models.Q(("status", "PENDING"), _negated=True),
                                ("decided_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dynamic_field_retirement_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "WITHDRAWN"), _negated=True),
                            ("decided_by", models.F("created_by")),
                            _connector="OR",
                        ),
                        name="ck_dynamic_field_retirement_withdrawn_by_asker",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "PENDING")),
                        fields=("field",),
                        name="uq_dynamic_field_retirement_one_pending",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dynamic_field_retirement_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.RunPython(rename_constraints, nothing),
        migrations.RunSQL(sql=FUNCTIONS_SQL + TRIGGERS_SQL, reverse_sql=GUARDS_REVERSE_SQL),
        migrations.RunPython(nothing, refuse_while_used),
    ]
