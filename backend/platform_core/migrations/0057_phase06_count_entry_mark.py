"""PHASE_06 / 06.4 rework (REV-0641): the snapshot point of a DEC-095 (c) wave.

A material-group OPENING count (``scope_material_ids``, no single place) replaces the whole stock of its group
when it is posted. It may do so only while nothing moved in the group since the count was submitted - the same
rule the normal count approval applies line by line (``COUNT_STALE``). The group's lots and places are not all
lines of the count (a receipt after the count creates a new lot), so the line figures frozen at submit cannot
show a later movement. ``scope_entry_mark`` stores the number of ledger entries of the group materials at
submit (taken under the per-material stock lock); the ledger is append-only (0052), so the number changes with
every later receipt, issue, return, move, reversal or count adjustment of a group material, whatever its
timestamp. NULL for every other count. CHECK ``ck_warehouse_cycle_count_scope_entry_mark``: NULL, or >= 0 on a
submitted count.

Reverse drops the column and its CHECK (nothing else depends on it). A group count submitted before the reverse
then has no mark after a new forward and is refused COUNT_STALE (count again) - the safe side; no stock row is
touched. Seeds nothing.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0056_phase06_unlotted_opening"),
    ]

    operations = [
        migrations.AddField(
            model_name="cyclecount",
            name="scope_entry_mark",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="cyclecount",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("scope_entry_mark__isnull", True),
                    models.Q(("scope_entry_mark__gte", 0), ("submitted_at__isnull", False)),
                    _connector="OR",
                ),
                name="ck_warehouse_cycle_count_scope_entry_mark",
            ),
        ),
    ]
