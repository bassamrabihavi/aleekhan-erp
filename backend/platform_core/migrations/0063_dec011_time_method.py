"""DEC-011 time-study method sheet (signed 1405/10/03; control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC):
the schema the signed rules need (reversible, additive). Engine: ``engineering/time_standards.py``.

* ``engineering_time_observation.operator_no`` (nullable SMALLINT 1..99, ``ck_..._operator_no``): item 1 "3 valid
  measurements from 3 different operators" - the operator's number inside one study, a study-local label and never
  a person's identity (DEC-080 stays: no name, no user id, no personnel number). Frozen with the raw row (the 0040
  frozen trigger of the observation names only the anomaly / exclusion columns).
* ``engineering_time_standard.basis`` MEASURED | ESTIMATE (items 1 + 7; an estimate is labelled «تخمین» and is
  never a FIRM delivery commitment), ``allowance_class`` SEATED | STANDING | HEAVY_OR_HOT with its
  ``allowance_fraction`` (item 4; the fraction is copied from the approved policy row, both or none,
  ``ck_..._allowance``) and ``revalidation_cause`` (item 8: machine / tool, method, number of people, part shape;
  only with the flag, ``ck_..._restudy_cause``; a material change is never a cause).
* ``trg_engineering_time_standard_d_frozen`` (0040): ``revalidation_cause`` joins the columns that may change
  outside DRAFT (it is set together with ``revalidation_required``).

Existing rows: every standard becomes MEASURED with no allowance (none was approved under a signed sheet: the
approval was closed until now), every observation has no operator number (it does not count towards the
distinct-operator rule).

Reverse: restores the 0040 frozen-trigger arguments byte-identically, then drops the constraints and columns.
Frozen data: no application code imported (only the frozen constants of migration 0040).
"""

from importlib import import_module

from django.db import migrations, models

G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
TABLE = "engineering_time_standard"
_FROZEN_NAME = f"trg_{TABLE}_d_frozen"
_col, _open, _volatile = G40.FROZEN[TABLE]


def _frozen_trigger(volatile: tuple[str, ...]) -> str:
    args = ", ".join(f"'{a}'" for a in (_col, _open, *volatile))
    return (
        f"DROP TRIGGER IF EXISTS {_FROZEN_NAME} ON public.{TABLE};\n"
        f"CREATE TRIGGER {_FROZEN_NAME} BEFORE UPDATE ON public.{TABLE} FOR EACH ROW EXECUTE FUNCTION "
        f"phase03_frozen_content({args});"
    )


FROZEN_FORWARD_SQL = _frozen_trigger((*_volatile, "revalidation_cause"))
FROZEN_REVERSE_SQL = _frozen_trigger(tuple(_volatile))
assert f"CREATE TRIGGER {_FROZEN_NAME} BEFORE UPDATE" in G40.GENERIC_FWD


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0062_dec011_matrix_v63"),
    ]

    operations = [
        migrations.AddField(
            model_name="timeobservation",
            name="operator_no",
            field=models.SmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="timestandard",
            name="allowance_class",
            field=models.CharField(blank=True, db_default="", max_length=16),
        ),
        migrations.AddField(
            model_name="timestandard",
            name="allowance_fraction",
            field=models.DecimalField(blank=True, decimal_places=4, max_digits=6, null=True),
        ),
        migrations.AddField(
            model_name="timestandard",
            name="basis",
            field=models.CharField(
                choices=[
                    ("MEASURED", "اندازه\u200cگیری\u200cشده"),  # noqa: RUF001 - Persian text
                    ("ESTIMATE", "تخمین"),
                ],
                db_default="MEASURED",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="timestandard",
            name="revalidation_cause",
            field=models.CharField(blank=True, db_default="", max_length=16),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("operator_no__isnull", True),
                    models.Q(("operator_no__gte", 1), ("operator_no__lte", 99)),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_operator_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("basis__in", ["MEASURED", "ESTIMATE"])),
                name="ck_engineering_time_standard_basis",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("allowance_class", ""), ("allowance_fraction__isnull", True)),
                    models.Q(
                        ("allowance_class__in", ["SEATED", "STANDING", "HEAVY_OR_HOT"]),
                        ("allowance_fraction__gte", 0),
                        ("allowance_fraction__lt", 1),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_allowance",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("revalidation_cause", ""),
                        ("revalidation_required", True),
                        _connector="OR",
                    ),
                    models.Q(
                        ("revalidation_cause", ""),
                        (
                            "revalidation_cause__in",
                            ["MACHINE_OR_TOOL", "METHOD", "PERSON_COUNT", "PART_SHAPE"],
                        ),
                        _connector="OR",
                    ),
                ),
                name="ck_engineering_time_standard_restudy_cause",
            ),
        ),
        migrations.RunSQL(sql=FROZEN_FORWARD_SQL, reverse_sql=FROZEN_REVERSE_SQL),
    ]
