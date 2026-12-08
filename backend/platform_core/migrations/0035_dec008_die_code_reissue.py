"""PHASE_03 / 03.4: DEC-008 amendment 2026-12-08 (REV-0335) - explicit re-issue of a cancelled die-code reservation
(reversible).

The employer decided that a die whose RESERVED code was cancelled may get its code again, but only through an
explicit action by ``engineering_approver`` with a mandatory reason, audited + outbox; never automatic. A CANCELLED
row stays terminal (0031); the re-issue is a NEW RESERVED row with the same 14-digit code (the live formula gives the
same sequence for the same (product number, material, die name) key), linked to the cancelled row:

* ``reissue_of_id`` (one re-issue per cancelled row, PROTECT) and ``reissue_reason`` (non-blank, CHECK);
* ``uq_engineering_die_code_ns_code`` becomes "one NON-CANCELLED row per code" - never two live / legacy rows with
  one code;
* the die-code guard (0031) refuses an insert that repeats a code already in the registry unless it is the explicit
  re-issue of that cancelled code: same code, same die, same (product, material, name key), parent CANCELLED;
* both new columns are immutable;
* the Django names of the new FK / unique constraint get the 0031 convention (``fk_`` / ``uq_``; the Django
  name is kept in the constraint comment and restored on reverse).

Reverse restores the 0031 guard and the unconditional unique constraint; PostgreSQL refuses the reverse once a
re-issue row exists (duplicate code) - a used re-issue needs a compensation plan, never a silent delete.
"""

from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models

G31 = import_module("platform_core.migrations.0031_phase03_db_guards")
TABLE = "engineering_die_code"

GUARD_HEAD = r"""
CREATE OR REPLACE FUNCTION engineering_die_code_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    rule record;
    prod record;
    mapped text;
"""
GUARD_SYS = r"""BEGIN
    IF TG_OP = 'INSERT' AND NEW.provenance_kind = 'SYS' THEN
        SELECT status, prefix_segment INTO rule
          FROM public.engineering_die_code_rule_revision WHERE id = NEW.rule_revision_id FOR SHARE;
        IF rule.status IS DISTINCT FROM 'ACTIVE' OR rule.prefix_segment IS DISTINCT FROM NEW.prefix_segment THEN
            RAISE EXCEPTION 'RULE_NOT_APPROVED: a die code is proposed only under an ACTIVE rule revision (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT product_type_id, product_no INTO prod FROM public.identity_product WHERE id = NEW.product_id;
        SELECT type_segment INTO mapped FROM public.engineering_die_code_type_segment
         WHERE rule_revision_id = NEW.rule_revision_id AND product_type_id = prod.product_type_id;
        IF mapped IS NULL OR mapped IS DISTINCT FROM NEW.type_segment THEN
            RAISE EXCEPTION 'ck_engineering_die_code_type_mapped: the product type has no / another segment in the active rule (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF prod.product_no IS DISTINCT FROM NEW.product_segment THEN
            RAISE EXCEPTION 'ck_engineering_die_code_product_segment: digits 7-10 are the product number (DEC-008)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
"""
GUARD_REISSUE = r"""    IF TG_OP = 'INSERT' AND NEW.reissue_of_id IS NULL AND EXISTS (
        SELECT 1 FROM public.engineering_die_code
         WHERE code_namespace = NEW.code_namespace AND code = NEW.code
    ) THEN
        RAISE EXCEPTION 'uq_engineering_die_code_ns_code: the code is already in the registry; a cancelled code comes back only by an explicit re-issue (DEC-008, REV-0335)'
            USING ERRCODE = 'unique_violation';
    END IF;
    IF TG_OP = 'INSERT' AND NEW.reissue_of_id IS NOT NULL THEN
        SELECT status, code, code_namespace, die_id, product_id, material, name_key INTO parent
          FROM public.engineering_die_code WHERE id = NEW.reissue_of_id FOR SHARE;
        IF parent.status IS DISTINCT FROM 'CANCELLED' OR parent.code IS DISTINCT FROM NEW.code
           OR parent.code_namespace IS DISTINCT FROM NEW.code_namespace OR parent.die_id IS DISTINCT FROM NEW.die_id
           OR NEW.die_id IS NULL OR parent.product_id IS DISTINCT FROM NEW.product_id
           OR parent.material IS DISTINCT FROM NEW.material OR parent.name_key IS DISTINCT FROM NEW.name_key
           OR NEW.status IS DISTINCT FROM 'RESERVED' THEN
            RAISE EXCEPTION 'ck_engineering_die_code_reissue_of: a re-issue is a RESERVED row of the same code, die and key as its CANCELLED parent (DEC-008, REV-0335)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
"""
GUARD_TAIL = r"""    IF TG_OP = 'UPDATE' AND OLD.die_id IS NOT NULL AND NEW.die_id IS DISTINCT FROM OLD.die_id THEN
        RAISE EXCEPTION 'ck_engineering_die_code_die_set_once: the die link of a code is set once'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
"""
IMMUTABLE_FWD = (
    "CREATE TRIGGER trg_engineering_die_code_b_immutable_reissue BEFORE UPDATE ON public.engineering_die_code "
    "FOR EACH ROW EXECUTE FUNCTION platform_immutable_columns('reissue_of_id', 'reissue_reason');"
)
IMMUTABLE_REV = (
    "DROP TRIGGER IF EXISTS trg_engineering_die_code_b_immutable_reissue ON public.engineering_die_code;"
)

GUARD_FWD = GUARD_HEAD + "    parent record;\n" + GUARD_SYS + GUARD_REISSUE + GUARD_TAIL
GUARD_REV = GUARD_HEAD + GUARD_SYS + GUARD_TAIL  # = 0031


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """0031 naming convention for the new constraints of ``reissue_of_id`` (only those)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(G31.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")) or list(cols) != ["reissue_of_id"]:
                continue
            new = G31._conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{G31._q(table)} RENAME CONSTRAINT {G31._q(conname)} TO {G31._q(new)}"
            )
            comment = G31._lit(G31.COMMENT_PREFIX + conname)
            cur.execute(f"COMMENT ON CONSTRAINT {G31._q(new)} ON public.{G31._q(table)} IS {comment}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(G31.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, _contype, cols, comment in cur.fetchall():
            if list(cols) == ["reissue_of_id"] and comment and comment.startswith(G31.COMMENT_PREFIX):
                old = comment.removeprefix(G31.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G31._q(conname)} ON public.{G31._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G31._q(table)} RENAME CONSTRAINT {G31._q(conname)} TO {G31._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0034_phase03_engine_numbers"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="diecode",
            name="uq_engineering_die_code_ns_code",
        ),
        migrations.AddField(
            model_name="diecode",
            name="reissue_of",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="reissued_as",
                to="platform_core.diecode",
            ),
        ),
        migrations.AddField(
            model_name="diecode",
            name="reissue_reason",
            field=models.TextField(blank=True, db_default=""),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "CANCELLED"), _negated=True),
                fields=("code_namespace", "code"),
                name="uq_engineering_die_code_ns_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("reissue_of__isnull", True), ("reissue_reason", "")),
                    models.Q(
                        ("provenance_kind", "SYS"),
                        ("reissue_of__isnull", False),
                        models.Q(("reissue_reason", ""), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_reissue",
            ),
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(GUARD_FWD, reverse_sql=GUARD_REV),
        migrations.RunSQL(IMMUTABLE_FWD, reverse_sql=IMMUTABLE_REV),
    ]
