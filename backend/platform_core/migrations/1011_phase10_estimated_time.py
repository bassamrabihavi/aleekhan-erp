"""PHASE_10 / 10.3l: a cost estimate says which of its lines rest on an estimated, not measured, time standard
(signed DEC-011, item 7; REV-1476). TEMPORARY NUMBER, see 1001.

``estimated_time`` on ``costing_estimate_line`` and ``costing_estimate``: true / false, NULL = not recorded. **Rows of
before this migration keep NULL**: they are frozen, and nothing is said about them that was not stored with them.

* A line of a time standard gets its value here, from ``engineering_time_standard.basis`` of the standard it names,
  whatever the writer sends. A material line is never true. An overhead line is charged on the labour minutes: the
  engine sends its value and the calculation checks it.
* The estimate gets its value when it is calculated: true when one of its lines is true. It never changes afterwards.

No price, rule version or input hash changes. Reverse: the columns are dropped with what they say; the standards still
have their basis. Frozen: no application code is imported.
"""

from django.db import migrations, models
from django.db.models import Q

FORWARD_SQL = """
CREATE FUNCTION phase10_estimate_line_time() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NEW.source_kind = 'TIME_STANDARD' THEN
        NEW.estimated_time := coalesce((SELECT basis = 'ESTIMATE' FROM public.engineering_time_standard
                                         WHERE id = NEW.source_id), false);
    ELSE
        NEW.estimated_time := coalesce(NEW.estimated_time, false);
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_estimate_line_time BEFORE INSERT ON public.costing_estimate_line
    FOR EACH ROW EXECUTE FUNCTION phase10_estimate_line_time();

CREATE FUNCTION phase10_estimate_time() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    labour boolean;
    overhead boolean;
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.estimated_time := NULL;
    ELSIF OLD.status = 'DRAFT' AND NEW.status = 'CALCULATED' THEN
        SELECT coalesce(bool_or(estimated_time), false),
               coalesce(bool_or(estimated_time) FILTER (WHERE component IN ('LABOUR', 'SETUP_LABOUR')), false),
               bool_or(estimated_time) FILTER (WHERE component = 'OVERHEAD' AND rate_revision_id IS NOT NULL)
          INTO NEW.estimated_time, labour, overhead
          FROM public.costing_estimate_line WHERE estimate_id = NEW.id;
        IF overhead IS NOT NULL AND overhead <> labour THEN
            RAISE EXCEPTION 'ck_costing_estimate_overhead_time: the overhead rests on the same minutes as the labour lines'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.estimated_time IS DISTINCT FROM OLD.estimated_time THEN
        RAISE EXCEPTION 'immutable_column: costing_estimate.estimated_time is written by the calculation'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_costing_estimate_time BEFORE INSERT OR UPDATE ON public.costing_estimate
    FOR EACH ROW EXECUTE FUNCTION phase10_estimate_time();
"""
REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_costing_estimate_time ON public.costing_estimate;
DROP FUNCTION IF EXISTS phase10_estimate_time();
DROP TRIGGER IF EXISTS trg_costing_estimate_line_time ON public.costing_estimate_line;
DROP FUNCTION IF EXISTS phase10_estimate_line_time();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1010_phase10_pay_deputies"),
    ]

    operations = [
        migrations.AddField(
            model_name="estimate",
            name="estimated_time",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="estimateline",
            name="estimated_time",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="estimateline",
            constraint=models.CheckConstraint(
                condition=~Q(component="MATERIAL") | Q(estimated_time__isnull=True) | Q(estimated_time=False),
                name="ck_costing_estimate_line_material_time",
            ),
        ),
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
