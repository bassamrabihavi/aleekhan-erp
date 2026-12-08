"""PHASE_03 / 03.3 domain engine: technical numbers of engineering change requests, technical packages and tool
fabrication requests (reversible).

The 03.2 schema gives these three tables a free-text technical number (``change_no``, ``package_no``,
``request_no``, UNIQUE) and leaves the numbering to the engine. The engine uses the PHASE_02 counter
``platform_number_counter`` (migration 0025, DEC-058 amendment 2026-11-14 pattern: ``<prefix>-<Jalali year>-<n>``,
at least 6 digits, forward only, one counter row per (kind, year), race-safe under the counter row lock). This
migration only widens the allowed counter kinds by three:

* ``eng_change``   -> ``EC-1405-000001`` (engineering change request, STATE_TRANSITIONS 6.6)
* ``tech_package`` -> ``TP-1405-000001`` (technical package, 6.7)
* ``fab_request``  -> ``TF-1405-000001`` (tool fabrication request, 6.8)

The number is a technical identifier only (no business meaning, gaps allowed). Reverse restores the 0025 CHECK; it is
refused by PostgreSQL (check_violation) once a counter row of a new kind exists - counter rows are never deleted
(0025 guard), so rolling back a used numbering needs a compensation plan, never a silent delete.
"""

from django.db import migrations

OLD_KINDS = ("customer", "order", "change_request")
NEW_KINDS = (*OLD_KINDS, "eng_change", "tech_package", "fab_request")


def _check(kinds: tuple[str, ...]) -> str:
    values = ", ".join(f"'{k}'" for k in kinds)
    return (
        "ALTER TABLE public.platform_number_counter DROP CONSTRAINT ck_number_counter_kind;\n"
        f"ALTER TABLE public.platform_number_counter ADD CONSTRAINT ck_number_counter_kind CHECK (kind IN ({values}));"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0033_dec062_matrix_v30"),
    ]

    operations = [
        migrations.RunSQL(_check(NEW_KINDS), reverse_sql=_check(OLD_KINDS)),
    ]
