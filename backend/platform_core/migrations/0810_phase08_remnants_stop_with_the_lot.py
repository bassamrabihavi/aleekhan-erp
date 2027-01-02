"""PHASE_08 / 08.5c (WORK-AHEAD, the phase is not formally started): when a material lot is put on hold or rejected, its
remnants in the store stop with it until each of them is inspected and decided again. Temporary number, see
``0800_phase08_quality_core``. No table, no row.

**DEC-170, APPROVED (a) by the employer (card, 2027-01-02 07:26 UTC; REV-1390).**

* ``phase08_lot_remnants_to_stop`` is the one place that says which ones, read by the service too: every lot that was cut
  from this one, at any depth, that is RELEASED and lies in the store. One that stands already keeps its own hold.
* The services put a hold on each (``warehouse/holds.py``). At commit the two triggers refuse for every writer that a
  lot was held or rejected while such a remnant is still free.
* The end of such a hold needs an inspection of the remnant that was submitted after the stop: 0807
  (``phase08_lot_stopped_at``, ``phase08_lot_under_inspection``, ``phase08_lot_release_refusal``).
* A remnant that lay not in the store when its parent was stopped gets no hold, since nothing could ever end one on an empty
  lot. It must not get stock while it is free (``phase08_remnant_missed_stop``): a count that finds something holds it
  (0809), a reversal that brings something back is refused until somebody puts the remnant on hold.
* A piece that comes back from production as a new remnant starts in quarantine while its parent is stopped (PHASE_06,
  kept for every writer by 0807). The same when the parent itself is free only because it was empty at the stop
  (``phase08_remnant_starts_stopped``, REV-1413): so at any depth.

Nothing is done for lots that were stopped before this migration. Reversible at any time. Frozen data: this file must not
import application code.
"""

from django.db import migrations

FORWARD_SQL = r"""
CREATE FUNCTION phase08_lot_remnants_to_stop(p_lot uuid) RETURNS SETOF uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE down(id) AS (
        SELECT id FROM public.warehouse_material_lot WHERE parent_lot_id = p_lot
        UNION
        SELECT l.id FROM public.warehouse_material_lot l JOIN down ON l.parent_lot_id = down.id
    )
    SELECT l.id FROM down JOIN public.warehouse_material_lot l ON l.id = down.id
     WHERE l.quality_status = 'RELEASED' AND public.phase08_lot_quantity(l.id) > 0 ORDER BY l.id
$fn$;

-- A lot that it was cut from was stopped, and neither a hold nor a released inspection of its own came after that.
CREATE FUNCTION phase08_remnant_missed_stop(p_lot uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.warehouse_material_lot l, LATERAL (SELECT public.phase08_lot_stopped_at(l.id) AS at) s
                    WHERE l.id = p_lot AND l.quality_status = 'RELEASED' AND s.at > l.created_at
                      AND NOT EXISTS (SELECT 1 FROM public.warehouse_quality_hold WHERE lot_id = l.id AND applied_at >= s.at)
                      AND NOT EXISTS (SELECT 1 FROM public.quality_lot_inspection
                                       WHERE material_lot_id = l.id AND disposition = 'RELEASE' AND submitted_at > s.at))
$fn$;

CREATE FUNCTION phase08_remnants_stopped() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    v_lot uuid := (to_jsonb(NEW)->>TG_ARGV[0])::uuid;
BEGIN
    -- a hold that came and ended in this transaction stops nothing any more
    IF (SELECT quality_status FROM public.warehouse_material_lot WHERE id = v_lot) <> 'RELEASED'
       AND EXISTS (SELECT 1 FROM public.phase08_lot_remnants_to_stop(v_lot)) THEN
        RAISE EXCEPTION 'ck_warehouse_material_lot_remnants_stopped: the remnants in the store are put on hold in the same transaction as their lot (DEC-170)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_warehouse_quality_hold_p08_remnants AFTER INSERT ON public.warehouse_quality_hold
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_remnants_stopped('lot_id');
CREATE CONSTRAINT TRIGGER trg_warehouse_material_lot_p08_remnants AFTER UPDATE OF quality_status ON public.warehouse_material_lot
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.quality_status = 'REJECTED' AND OLD.quality_status <> 'REJECTED')
    EXECUTE FUNCTION phase08_remnants_stopped('id');

CREATE FUNCTION phase08_remnant_starts_stopped() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF public.phase08_remnant_missed_stop(NEW.parent_lot_id) THEN
        RAISE EXCEPTION 'ck_warehouse_material_lot_remnant_of_released: a lot above was stopped while the parent of this remnant was empty; it starts in quarantine (DEC-170)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_material_lot_p08_start BEFORE INSERT ON public.warehouse_material_lot
    FOR EACH ROW WHEN (NEW.parent_lot_id IS NOT NULL AND NEW.quality_status = 'RELEASED') EXECUTE FUNCTION phase08_remnant_starts_stopped();

CREATE FUNCTION phase08_remnant_arrives_stopped() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF public.phase08_remnant_missed_stop(NEW.lot_id) THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_remnant_stopped: its lot was stopped while this remnant was empty; put the remnant on hold first (DEC-170)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_stock_ledger_p08_remnant BEFORE INSERT ON public.warehouse_stock_ledger
    FOR EACH ROW WHEN (NEW.kind NOT IN ('COUNT_ADJUSTMENT_IN', 'MOVE') AND NEW.to_location_id IS NOT NULL) EXECUTE FUNCTION phase08_remnant_arrives_stopped();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_warehouse_stock_ledger_p08_remnant ON public.warehouse_stock_ledger;
DROP FUNCTION IF EXISTS phase08_remnant_arrives_stopped();
DROP TRIGGER IF EXISTS trg_warehouse_material_lot_p08_start ON public.warehouse_material_lot;
DROP FUNCTION IF EXISTS phase08_remnant_starts_stopped();
DROP TRIGGER IF EXISTS trg_warehouse_material_lot_p08_remnants ON public.warehouse_material_lot;
DROP TRIGGER IF EXISTS trg_warehouse_quality_hold_p08_remnants ON public.warehouse_quality_hold;
DROP FUNCTION IF EXISTS phase08_remnants_stopped();
DROP FUNCTION IF EXISTS phase08_remnant_missed_stop(uuid);
DROP FUNCTION IF EXISTS phase08_lot_remnants_to_stop(uuid);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0809_phase08_count_raises_released_lot"),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
