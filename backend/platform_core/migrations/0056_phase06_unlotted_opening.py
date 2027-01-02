"""PHASE_06 / 06.4: DEC-095 option (c) APPROVED by the employer (2026-12-22 13:33 UTC, card; control/decisions/
DEC-094_PHASE06_PACKET.md, DEC-095 section): the system stock starts from the ACCOUNTED Rahkaran snapshot totals
as **one unlotted lot per material** (no grade, no place inside the warehouse), usable only for lines without a
grade requirement; afterwards each material group that gets an APPROVED physical opening count replaces its
unlotted opening (closed out by ledger entries, never deleted).

Why a migration (the 0051 schema cannot express it): the lot needs a durable kind (a lot-number convention is
not a flag - a receipt could create a lot of that number), "one per material" must be a UNIQUE, the lot must
never carry a grade / expiry / customer owner / receipt (CHECK), and the ledger must keep the two openings
apart (an opening from a snapshot posts only an UNLOTTED lot and an UNLOTTED lot opens only from a snapshot,
once; no count gain or remnant flows into it). Everything else (OPENING entry naming an ACCOUNTED snapshot) is
already in 0051 / 0052.

Operations (named CHECK / UNIQUE in the model options, as in 0051): ``lot_kind`` gains UNLOTTED (its value
CHECK is re-created), ``uq_warehouse_material_lot_one_unlotted``, ``ck_warehouse_material_lot_unlotted_shape``
and the trigger ``trg_warehouse_stock_ledger_a_unlotted`` (fires before the 0052 ledger trigger). Reverse:
refused while an UNLOTTED lot exists (``PHASE06_UNLOTTED_ROLLBACK_REFUSED``; nothing is deleted), otherwise it
drops the trigger / function and restores the 0051 constraint and field exactly. Seeds nothing.
"""

from django.db import migrations, models

FORWARD_SQL = r"""
CREATE FUNCTION phase06_ledger_unlotted_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    k text;
BEGIN
    SELECT lot_kind INTO k FROM public.warehouse_material_lot WHERE id = NEW.lot_id;
    IF NEW.kind = 'OPENING' AND ((NEW.source_snapshot_id IS NOT NULL) IS DISTINCT FROM (k = 'UNLOTTED')) THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_unlotted_opening: an opening from a snapshot posts an UNLOTTED lot and an UNLOTTED lot opens only from a snapshot (DEC-095 (c))'
            USING ERRCODE = 'check_violation';
    END IF;
    IF k = 'UNLOTTED' AND NEW.kind = 'OPENING' AND EXISTS (
        SELECT 1 FROM public.warehouse_stock_ledger WHERE lot_id = NEW.lot_id) THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_unlotted_opening_once: an UNLOTTED lot is opened once (DEC-095 (c))'
            USING ERRCODE = 'check_violation';
    END IF;
    IF k = 'UNLOTTED' AND NEW.to_location_id IS NOT NULL
       AND NEW.kind IN ('RECEIPT', 'COUNT_ADJUSTMENT_IN', 'REMNANT_SPLIT') THEN
        RAISE EXCEPTION 'ck_warehouse_stock_ledger_unlotted_no_inflow: no receipt, count gain or remnant goes into an UNLOTTED lot (DEC-095 (c))'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_stock_ledger_a_unlotted BEFORE INSERT ON public.warehouse_stock_ledger
    FOR EACH ROW EXECUTE FUNCTION phase06_ledger_unlotted_guard();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS trg_warehouse_stock_ledger_a_unlotted ON public.warehouse_stock_ledger;
DROP FUNCTION IF EXISTS phase06_ledger_unlotted_guard();
"""

REFUSE_REVERSE_SQL = r"""
DO $do$
BEGIN
    IF EXISTS (SELECT 1 FROM public.warehouse_material_lot WHERE lot_kind = 'UNLOTTED') THEN
        RAISE EXCEPTION 'PHASE06_UNLOTTED_ROLLBACK_REFUSED: an UNLOTTED lot exists (warehouse_material_lot); nothing is deleted';
    END IF;
END;
$do$;
"""

_OLD_CHOICES = [
    ("LOT", "Lot / batch"),
    ("ROLL", "Roll (own measured quantity, never a unit factor, C-228)"),
    ("REMNANT", "Remnant of a parent lot (DEC-105 open)"),
]


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0055_phase06_snapshot_same_as_of")]

    operations = [
        migrations.RemoveConstraint(model_name="materiallot", name="ck_warehouse_material_lot_lot_kind"),
        migrations.AlterField(
            model_name="materiallot",
            name="lot_kind",
            field=models.CharField(
                choices=[
                    *_OLD_CHOICES,
                    ("UNLOTTED", "Unlotted opening from the Rahkaran total (DEC-095 (c))"),
                ],
                max_length=8,
            ),
        ),
        migrations.AddConstraint(
            model_name="materiallot",
            constraint=models.CheckConstraint(
                condition=models.Q(lot_kind__in=["LOT", "ROLL", "REMNANT", "UNLOTTED"]),
                name="ck_warehouse_material_lot_lot_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="materiallot",
            constraint=models.UniqueConstraint(
                condition=models.Q(lot_kind="UNLOTTED"),
                fields=("material",),
                name="uq_warehouse_material_lot_one_unlotted",
            ),
        ),
        migrations.AddConstraint(
            model_name="materiallot",
            constraint=models.CheckConstraint(
                condition=~models.Q(lot_kind="UNLOTTED")
                | models.Q(
                    expiry_date__isnull=True,
                    grade_text__isnull=True,
                    owner_kind="COMPANY",
                    receipt__isnull=True,
                    supply_order_line__isnull=True,
                ),
                name="ck_warehouse_material_lot_unlotted_shape",
            ),
        ),
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
        # last operation: its reverse runs first and refuses while an UNLOTTED lot exists
        migrations.RunSQL(migrations.RunSQL.noop, REFUSE_REVERSE_SQL),
    ]
