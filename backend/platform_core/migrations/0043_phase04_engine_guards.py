"""PHASE_04 / 04.3 domain engine: (1) the DB side of the technical-package release rule set of DEC-075 (a)
APPROVED (employer 2026-12-17; control/decisions/DEC-010_PACKET.md) and (2) the technical numbers
of the PHASE_04 records (reversible).

1. Release guard.

DEC-063 REJECTED a tooling-only release and locked RELEASED until PHASE_04 (migration 0031, function
``engineering_package_guard``: every APPROVED -> RELEASED was refused with ``RULE_NOT_APPROVED``). DEC-075 (a)
replaces the lock by the N-2 rule set, enforced by the engine (``engineering/release.py``: approved BOM with every
line resolved and every waste value from an approved source, approved OPC without a cycle, no unpublished time
shown as a value). This guard is the defence in depth under it: a package reaches RELEASED only while its style
revision has an APPROVED BOM revision **and** an APPROVED OPC revision, and ``released_by`` / ``released_at`` are
named (the engine also refuses the package maker as releaser, DEC-032).
The rest of the function (the DEC-009 disputed-cliche check on submit) is unchanged.

2. Numbers. The 04.2 schema gives BOM / OPC revisions, time studies, time standards and production sheets a
free-text technical number (UNIQUE); the engine numbers them with the PHASE_02 counter ``platform_number_counter``
(0025 / 0034 pattern ``<prefix>-<Jalali year>-<n>``, at least 6 digits, forward only, race-safe). The allowed
counter kinds grow by five: ``bom_revision`` (BM), ``opc_revision`` (OP), ``time_study`` (TS), ``time_standard``
(ST), ``prod_sheet`` (PS). Technical identifiers only (no business meaning, gaps allowed).

Reverse: restores the 0031 function body byte-identically (the lock is back) and the 0034 counter CHECK.
PostgreSQL keeps RELEASED rows written meanwhile (no data change on reverse; a used release history needs a
compensation plan) and refuses the CHECK reverse once a counter row of a new kind exists (counter rows are never
deleted, 0025).
Frozen data: no application code imported (only the frozen SQL text / constants of migrations 0031 and 0034).
"""

from importlib import import_module

from django.db import migrations

_g31 = import_module("platform_core.migrations.0031_phase03_db_guards")
_n34 = import_module("platform_core.migrations.0034_phase03_engine_numbers")
OLD_KINDS: tuple[str, ...] = _n34.NEW_KINDS
NEW_KINDS = (*OLD_KINDS, "bom_revision", "opc_revision", "time_study", "time_standard", "prod_sheet")
_START = "CREATE FUNCTION engineering_package_guard()"
_i = _g31.FUNCTIONS_SQL.index(_START)
_j = _g31.FUNCTIONS_SQL.index("$fn$;", _i) + len("$fn$;")
# the 0031 body as it was created (byte-identical; CREATE OR REPLACE keeps the trigger)
REVERSE_SQL: str = "CREATE OR REPLACE FUNCTION" + _g31.FUNCTIONS_SQL[_i + len("CREATE FUNCTION") : _j]
assert "DEC-063 REJECTED a tooling-only release" in REVERSE_SQL

FORWARD_SQL = r"""
CREATE OR REPLACE FUNCTION engineering_package_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    -- DEC-075 (a) APPROVED: RELEASED only with an APPROVED BOM and an APPROVED OPC revision of the package's
    -- style revision (the engine checks the full N-2 rule set before; this is the defence in depth)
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


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0042_dec074_matrix_v40"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
        migrations.RunSQL(_n34._check(NEW_KINDS), reverse_sql=_n34._check(OLD_KINDS)),
    ]
