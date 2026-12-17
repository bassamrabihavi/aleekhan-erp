"""PHASE_04 / 04.3 rework (REV-0431): a RELEASED technical package pins the exact BOM and OPC revision its
release check covered (reversible).

Decision applied: DEC-075 (a) APPROVED (release rule set) and DEC-079 (a) APPROVED (the production sheet is a
snapshot "from the released package BOM"). The employer question "a newer BOM / OPC approved after a release"
is asked with the recommended option *a new revision requires a new release* (DEC-068 default after 2 h); this
migration implements exactly that and nothing more: the released package keeps its pins, a sheet is built from
the pinned revisions only, and only a new release (new package revision, the supersede path of 0043) moves to a
newer BOM / OPC.

Schema (``engineering_technical_package``):

* ``released_bom_revision`` / ``released_opc_revision`` (nullable PROTECT FKs, ``fk_`` names of the 0031
  convention, indexed); CHECKs: both or none (``ck_engineering_package_release_pin_pair``), pins only on a
  released row (``ck_engineering_package_release_pin_released``), RELEASED => pinned
  (``ck_engineering_package_released_pinned``).
* ``trg_engineering_technical_package_d_frozen`` (0031): the two pin columns join the columns that may change
  outside DRAFT, so the release can set them; the package guard below then makes them write-once.
* ``engineering_package_guard`` (0043 body + pins): on the transition to RELEASED both pins are set and are the
  APPROVED BOM / OPC revisions of the package's style revision (rows locked FOR SHARE,
  ``ck_engineering_package_release_bom_opc``); at any other update the pins never change
  (``ck_engineering_package_release_pin_immutable``).
* ``phase04_production_sheet_guard`` (0040): a sheet's BOM / OPC revision is the one pinned by its RELEASED
  package (``ck_engineering_production_sheet_released``) - no longer "whatever is APPROVED now".

Backfill: a package RELEASED before this migration gets its pins from its own ``engineering.package.released``
outbox payload (the ids the release check named); without such an event the RELEASED-pinned CHECK refuses the
migration (never a guessed pin). SUPERSEDED packages are terminal and keep no pin.

Reverse: restores the 0043 package guard, the 0040 sheet guard and the 0031 frozen-trigger arguments
byte-identically, then drops the constraints, indexes and columns (the pins are lost; the outbox payload keeps
them).
Frozen data: no application code imported (only the frozen SQL / constants of migrations 0031, 0040, 0043).
"""

from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models

G31 = import_module("platform_core.migrations.0031_phase03_db_guards")
G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
G43 = import_module("platform_core.migrations.0043_phase04_engine_guards")
TABLE = "engineering_technical_package"
PIN_COLS = ("released_bom_revision_id", "released_opc_revision_id")

# ------------------------------------------------------------------------------------------- frozen trigger
_FROZEN_NAME = f"trg_{TABLE}_d_frozen"
_col, _open, _volatile = G31.FROZEN[TABLE]


def _frozen_trigger(volatile: tuple[str, ...]) -> str:
    args = ", ".join(f"'{a}'" for a in (_col, _open, *volatile))
    return (
        f"DROP TRIGGER IF EXISTS {_FROZEN_NAME} ON public.{TABLE};\n"
        f"CREATE TRIGGER {_FROZEN_NAME} BEFORE UPDATE ON public.{TABLE} FOR EACH ROW EXECUTE FUNCTION "
        f"phase03_frozen_content({args});"
    )


FROZEN_FORWARD_SQL = _frozen_trigger((*_volatile, *PIN_COLS))
FROZEN_REVERSE_SQL = _frozen_trigger(tuple(_volatile))
assert f"CREATE TRIGGER {_FROZEN_NAME} BEFORE UPDATE" in G31.GENERIC_FWD

# ------------------------------------------------------------------------------------------- package guard
PACKAGE_GUARD_REVERSE_SQL: str = G43.FORWARD_SQL  # the 0043 body, byte-identical
PACKAGE_GUARD_SQL = r"""
CREATE OR REPLACE FUNCTION engineering_package_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    b_ok boolean;
    o_ok boolean;
BEGIN
    -- DEC-075 (a) APPROVED: RELEASED only with an APPROVED BOM and an APPROVED OPC revision of the package's
    -- style revision (the engine checks the full N-2 rule set before; this is the defence in depth).
    -- REV-0431: the release pins exactly those two revisions; the pins are write-once.
    IF NEW.status = 'RELEASED' AND OLD.status IS DISTINCT FROM 'RELEASED' THEN
        IF NEW.released_by_id IS NULL OR NEW.released_at IS NULL THEN
            RAISE EXCEPTION 'ck_engineering_package_release_named: a release names the releaser and the time (DEC-075)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.engineering_bom_revision b
                        WHERE b.style_revision_id = NEW.style_revision_id AND b.status = 'APPROVED')
           OR NOT EXISTS (SELECT 1 FROM public.engineering_opc_revision o
                           WHERE o.style_revision_id = NEW.style_revision_id AND o.status = 'APPROVED') THEN
            RAISE EXCEPTION 'ck_engineering_package_release_bom_opc: RULE_NOT_APPROVED - a package is released only with an APPROVED BOM and an APPROVED OPC revision of its style revision (DEC-075)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.released_bom_revision_id IS NULL OR NEW.released_opc_revision_id IS NULL THEN
            RAISE EXCEPTION 'ck_engineering_package_released_pinned: a release pins the BOM and the OPC revision it covered (REV-0431)'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT true INTO b_ok FROM public.engineering_bom_revision b
         WHERE b.id = NEW.released_bom_revision_id AND b.style_revision_id = NEW.style_revision_id
           AND b.status = 'APPROVED' FOR SHARE;
        SELECT true INTO o_ok FROM public.engineering_opc_revision o
         WHERE o.id = NEW.released_opc_revision_id AND o.style_revision_id = NEW.style_revision_id
           AND o.status = 'APPROVED' FOR SHARE;
        IF b_ok IS NOT TRUE OR o_ok IS NOT TRUE THEN
            RAISE EXCEPTION 'ck_engineering_package_release_bom_opc: RULE_NOT_APPROVED - the pinned BOM / OPC revisions are the APPROVED revisions of the package''s style revision (DEC-075, REV-0431)'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.released_bom_revision_id IS DISTINCT FROM OLD.released_bom_revision_id
          OR NEW.released_opc_revision_id IS DISTINCT FROM OLD.released_opc_revision_id THEN
        RAISE EXCEPTION 'ck_engineering_package_release_pin_immutable: the BOM / OPC revision of a release never changes (a newer revision needs a new release; REV-0431)'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.status = 'DRAFT' AND NEW.status = 'UNDER_REVIEW' AND EXISTS (
        SELECT 1 FROM public.engineering_package_item i
          JOIN public.engineering_cliche_revision cr ON cr.id = i.cliche_revision_id
          JOIN public.engineering_cliche c ON c.id = cr.cliche_id
         WHERE i.package_id = NEW.id AND c.status = 'DISPUTED') THEN
        RAISE EXCEPTION 'ck_engineering_package_item_cliche_not_disputed: a disputed cliche cannot enter a package (DEC-009)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
"""

# ------------------------------------------------------------------------------------------- sheet guard
_S = "CREATE FUNCTION phase04_production_sheet_guard()"
_i = G40.FUNCTIONS_SQL.index(_S)
_j = G40.FUNCTIONS_SQL.index("$fn$;", _i) + len("$fn$;")
# the 0040 body as it was created (byte-identical; CREATE OR REPLACE keeps the trigger)
SHEET_GUARD_REVERSE_SQL: str = (
    "CREATE OR REPLACE FUNCTION" + G40.FUNCTIONS_SQL[_i + len("CREATE FUNCTION") : _j]
)
assert "b.id = NEW.bom_revision_id AND b.status = 'APPROVED'" in SHEET_GUARD_REVERSE_SQL
SHEET_GUARD_SQL = r"""
CREATE OR REPLACE FUNCTION phase04_production_sheet_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.pdf_document_revision_id IS NOT NULL
           AND NEW.pdf_document_revision_id IS DISTINCT FROM OLD.pdf_document_revision_id THEN
            RAISE EXCEPTION 'ck_engineering_production_sheet_pdf_once: the PDF of an issued sheet is set once'
                USING ERRCODE = 'restrict_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- REV-0431: the BOM / OPC revision of a sheet is the one pinned by its RELEASED package (a newer approved
    -- revision needs a new release first)
    IF NOT EXISTS (
        SELECT 1 FROM public.identity_serial s
          JOIN public.engineering_technical_package p ON p.style_revision_id = s.style_revision_id
          JOIN public.identity_serial_snapshot sn ON sn.serial_id = s.id
         WHERE s.id = NEW.serial_id AND p.id = NEW.technical_package_id AND p.status = 'RELEASED'
           AND p.released_bom_revision_id = NEW.bom_revision_id
           AND p.released_opc_revision_id = NEW.opc_revision_id
           AND sn.id = NEW.serial_snapshot_id) THEN
        RAISE EXCEPTION 'ck_engineering_production_sheet_released: a sheet is issued from a RELEASED package with the BOM / OPC revisions that package pinned, of the serial''s style revision'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
"""

# ------------------------------------------------------------------------------------------- backfill
BACKFILL_SQL = """
UPDATE public.engineering_technical_package p
   SET released_bom_revision_id = (e.payload ->> 'bom_revision_id')::uuid,
       released_opc_revision_id = (e.payload ->> 'opc_revision_id')::uuid
  FROM (SELECT DISTINCT ON (payload ->> 'id') payload
          FROM public.platform_outbox_event
         WHERE event_type = 'engineering.package.released'
         ORDER BY payload ->> 'id', id DESC) e
 WHERE p.status = 'RELEASED' AND p.released_bom_revision_id IS NULL
   AND e.payload ->> 'id' = p.id::text;
"""


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """0031 naming convention for the two new FKs (only those)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(G31.CONSTRAINTS_SQL, [[TABLE]])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if (
                conname.startswith(("fk_", "uq_"))
                or contype != "f"
                or list(cols) not in [[c] for c in PIN_COLS]
            ):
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
            if list(cols) in [[c] for c in PIN_COLS] and comment and comment.startswith(G31.COMMENT_PREFIX):
                old = comment.removeprefix(G31.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G31._q(conname)} ON public.{G31._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G31._q(table)} RENAME CONSTRAINT {G31._q(conname)} TO {G31._q(old)}"
                )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0043_phase04_engine_guards"),
    ]

    operations = [
        migrations.AddField(
            model_name="technicalpackage",
            name="released_bom_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.bomrevision",
            ),
        ),
        migrations.AddField(
            model_name="technicalpackage",
            name="released_opc_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.opcrevision",
            ),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["released_bom_revision"], name="ix_etpk_released_bom"),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["released_opc_revision"], name="ix_etpk_released_opc"),
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(FROZEN_FORWARD_SQL, reverse_sql=FROZEN_REVERSE_SQL),
        migrations.RunSQL(BACKFILL_SQL, reverse_sql=migrations.RunSQL.noop),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("released_bom_revision__isnull", True), ("released_opc_revision__isnull", True)
                    ),
                    models.Q(
                        ("released_bom_revision__isnull", False), ("released_opc_revision__isnull", False)
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_package_release_pin_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("released_bom_revision__isnull", True), ("released_at__isnull", False), _connector="OR"
                ),
                name="ck_engineering_package_release_pin_released",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "RELEASED"), _negated=True),
                    ("released_bom_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_package_released_pinned",
            ),
        ),
        migrations.RunSQL(PACKAGE_GUARD_SQL, reverse_sql=PACKAGE_GUARD_REVERSE_SQL),
        migrations.RunSQL(SHEET_GUARD_SQL, reverse_sql=SHEET_GUARD_REVERSE_SQL),
    ]
