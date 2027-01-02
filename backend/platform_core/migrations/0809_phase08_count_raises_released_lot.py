"""PHASE_08 / 08.4c (WORK-AHEAD, the phase is not formally started): an approved count that adds quantity to a RELEASED
material lot puts the whole lot on hold until a new inspection is recorded and decided (DEC-162). Temporary number, see
``0800_phase08_quality_core``. No table, no row.

**DEC-162, PROVISIONAL (option a) by the 2-hour rule DEC-068; the employer card of 2026-12-25 01:32 UTC is unanswered. This is not
an employer decision.** To take it back: reverse this migration and let ``HoldGuard.raised_by_count`` answer nothing.
Lots that are on hold by then stay on hold until they are inspected.

**This is the last migration of PHASE_08 now (before: 0808).**

* ``phase08_lots_raised_by_count`` is the one place of the rule, read by the services too: the RELEASED lots whose
  adjustments of this count add up to more than zero. Pieces found at one place and missing at another of the same lot
  are no surplus.
* INTERIM rule 7 (integration notes, section 34) stands: a lot that never was in quarantine and was never inspected is
  free, so it is not held. A remnant counts as inspected goods when a lot that it was cut from does (REV-1380), for
  a count on the remnant and for the end of its own hold: both sides ask ``phase08_lot_under_inspection`` of 0807, so
  what is held here is not freed there without an inspection. A later hold or rejection of the parent does not reach
  the remnant (REV-1390, open question).
* The trigger looks at commit: the hold must exist by then, whoever wrote the entries. The release of that hold is
  already guarded by 0807 (a hold that came after the inspection, and more in the lot than was inspected).

Reversible at any time. Frozen data: this file must not import application code.
"""

from django.db import migrations

FORWARD_SQL = r"""
CREATE FUNCTION phase08_lots_raised_by_count(p_count uuid) RETURNS SETOF uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT l.id FROM public.warehouse_stock_ledger e JOIN public.warehouse_material_lot l ON l.id = e.lot_id
     WHERE e.cycle_count_id = p_count AND e.kind IN ('COUNT_ADJUSTMENT_IN', 'COUNT_ADJUSTMENT_OUT') AND l.quality_status = 'RELEASED'
       AND public.phase08_lot_under_inspection(l.id)
     GROUP BY l.id HAVING sum(CASE e.kind WHEN 'COUNT_ADJUSTMENT_IN' THEN e.qty ELSE -e.qty END) > 0 ORDER BY l.id
$fn$;

CREATE FUNCTION phase08_count_raise_held() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.lot_id IN (SELECT public.phase08_lots_raised_by_count(NEW.cycle_count_id)) THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_count_raise_held: a released lot that a count raised is put on hold in the same transaction (DEC-162, provisional)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_warehouse_stock_ledger_p08_count_raise AFTER INSERT ON public.warehouse_stock_ledger
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.kind = 'COUNT_ADJUSTMENT_IN') EXECUTE FUNCTION phase08_count_raise_held();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_warehouse_stock_ledger_p08_count_raise ON public.warehouse_stock_ledger;
DROP FUNCTION IF EXISTS phase08_count_raise_held();
DROP FUNCTION IF EXISTS phase08_lots_raised_by_count(uuid);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0808_phase08_matrix_v81"),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
