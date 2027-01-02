"""PHASE_09 / 09.7d (WORK-AHEAD): a count that was started by mistake can be cancelled (reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. DEC-131, F-2;
docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 43. **Seeds nothing.**

An OPEN count hides the stock of its place from the person who started it (09.7b) and had no end of its own
when nothing was counted. New last state ``CANCELLED``, with who, when and why:

* only from OPEN and only by the person who started the count (``ck_fg_count_cancelled_by_starter``);
* only while the count has no line (``ck_fg_count_cancel_without_lines``). A line locks its count before it is
  written (``phase09_count_line_guard``, 0904), so the two wait for each other: a cancel that waited for a line
  sees it and is refused, a line that waited for a cancel finds the count CANCELLED and is refused;
* nothing is posted and nothing of the count changes afterwards.

Replaced: the CHECKs ``ck_fg_count_state`` and ``ck_fg_count_submitted``, three trigger lists of ``fg_count``
(0904) and the text of ``phase09_count_guard`` (0904), whose rules for the other steps stay as they were.

Reverse: everything as it was, the text byte for byte. **Refused** (``PHASE09_ROLLBACK_REFUSED``) while a
cancelled count exists: the earlier tables have no place for who, when and why.
Frozen data: this file must not import application code (only the frozen texts of earlier migrations).
"""

import re
from importlib import import_module
from typing import Any

import django.db.models.deletion
from django.db import migrations, models
from django.db.models.functions import Length, Trim
from django.db.models.lookups import GreaterThanOrEqual, LessThanOrEqual

_stock = import_module("platform_core.migrations.0904_phase09_fg_stock_guards")
_p04 = _stock._p04

COLUMNS = ("cancelled_by_id", "cancelled_at", "cancel_reason")
EDGE = "OPEN>CANCELLED"


# ------------------------------------------------------------------------------------------ guards
AFTER_LOCK = "    PERFORM public.phase09_require_read_committed();\n"
CANCEL = """    IF NEW.state = 'CANCELLED' THEN
        IF NEW.cancelled_by_id IS DISTINCT FROM NEW.updated_by_id THEN
            RAISE EXCEPTION 'ck_fg_count_step_by_actor: who cancels is the person who takes the step' USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.fg_count_line WHERE count_id = NEW.id) THEN
            RAISE EXCEPTION 'ck_fg_count_cancel_without_lines: a count with lines is submitted and decided, not cancelled (DEC-131)' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
"""


def _guard() -> tuple[str, str]:
    """``phase09_count_guard`` with the cancel before the rules of the other steps, and as it was."""
    found = re.search(r"CREATE (FUNCTION phase09_count_guard\(.*?\n\$fn\$;)", _stock.FUNCTIONS_SQL, re.DOTALL)
    if found is None or found[1].count(AFTER_LOCK) != 1:
        raise RuntimeError("phase09_count_guard of 0904 is not the expected text")
    before = "CREATE OR REPLACE " + found[1]
    return before.replace(AFTER_LOCK, AFTER_LOCK + CANCEL), before


GUARD_SQL, GUARD_REVERSE_SQL = _guard()


def _triggers() -> tuple[str, str]:
    """The trigger lists of 0904 with the new state, and as they were."""
    col, steps = _stock.STEPS["fg_count"]
    pairs = [v for item in steps.items() for v in item]
    lists = (
        ("a_terminal", "BEFORE UPDATE", "platform_reject_terminal_update", _stock.TERMINAL["fg_count"], ("CANCELLED",)),
        ("c_lifecycle", "BEFORE INSERT OR UPDATE", "phase03_state_guard", (col, *_stock.LIFECYCLES["fg_count", col]), (EDGE,)),
        ("d_step_columns", "BEFORE UPDATE", "phase09_set_on_transition", (col, *pairs), tuple(v for c in COLUMNS for v in (c, "CANCELLED"))),
    )  # fmt: skip
    fwd: list[str] = []
    rev: list[str] = []
    for name, when, call, old, new in lists:
        drop = f"DROP TRIGGER trg_fg_count_{name} ON public.fg_count;"
        create = f"CREATE TRIGGER trg_fg_count_{name} {when} ON public.fg_count FOR EACH ROW EXECUTE FUNCTION {call}"
        for out, values in ((fwd, (*old, *new)), (rev, old)):
            out.append(f"{drop}\n{create}({', '.join(repr(v) for v in values)});")
    return "\n".join(fwd), "\n".join(rev)


TRIGGERS_SQL, TRIGGERS_REVERSE_SQL = _triggers()


# ------------------------------------------------------------------------------------------ names
def _foreign_key(cur: Any) -> Any:
    cur.execute(_p04.CONSTRAINTS_SQL, [["fg_count"]])
    (found,) = [r for r in cur.fetchall() if r[2] == "f" and list(r[3]) == ["cancelled_by_id"]]
    return found


def _rename(cur: Any, old: str, new: str, comment: str) -> None:
    table = "public.fg_count"
    cur.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {_p04._q(old)} TO {_p04._q(new)}")
    cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(new)} ON {table} IS {comment}")


def rename_forward(apps: Any, schema_editor: Any) -> None:
    """The name of the key as everywhere in the phase (``fk_...``)."""
    with schema_editor.connection.cursor() as cur:
        conname, table, _contype, cols, _comment = _foreign_key(cur)
        new = _p04._conventional("fk", table, list(cols))
        _rename(cur, conname, new, _p04._lit(_p04.COMMENT_PREFIX + conname))


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        conname, _table, _contype, _cols, comment = _foreign_key(cur)
        _rename(cur, conname, comment.removeprefix(_p04.COMMENT_PREFIX), "NULL")


# ------------------------------------------------------------------------------------------ rollback
def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a rollback: refused while a cancelled count exists."""
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM public.fg_count WHERE state = 'CANCELLED')")
        if cur.fetchone()[0]:
            raise RuntimeError(
                "PHASE09_ROLLBACK_REFUSED: cancelled counts exist in fg_count"
                " (the earlier states have no place for who, when and why)"
            )


# ------------------------------------------------------------------------------------------ checks
def _submitted(*without: str) -> models.CheckConstraint:
    """Submitted with person and time in every state but these."""
    some = models.Q(("state__in", list(without)))
    given = models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False))
    empty = models.Q(("submitted_at__isnull", True), ("submitted_by__isnull", True))
    return models.CheckConstraint(condition=(~some & given) | (some & empty), name="ck_fg_count_submitted")


def _state(*values: str) -> models.CheckConstraint:
    return models.CheckConstraint(condition=models.Q(("state__in", list(values))), name="ck_fg_count_state")


CANCELLED = models.Q(("state", "CANCELLED"))
STATE = models.CharField(
    choices=[
        ("OPEN", "Being counted (the expected quantity is not stored yet: blind)"),
        ("SUBMITTED", "Submitted (the database wrote the expected quantities)"),
        ("APPROVED", "Approved by another person, the differences are posted"),
        ("REJECTED", "Rejected, nothing posted"),
        ("CANCELLED", "Cancelled by its starter before the first line, nothing posted"),
    ],
    db_default="OPEN",
    max_length=9,
)


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0910_phase09_frozen_allocations")]

    operations = [
        migrations.RemoveConstraint(model_name="fgcount", name="ck_fg_count_state"),
        migrations.RemoveConstraint(model_name="fgcount", name="ck_fg_count_submitted"),
        migrations.AddField(
            model_name="fgcount",
            name="cancel_reason",
            field=models.CharField(blank=True, max_length=500, null=True),
        ),
        migrations.AddField(
            model_name="fgcount", name="cancelled_at", field=models.DateTimeField(blank=True, null=True)
        ),
        migrations.AddField(
            model_name="fgcount",
            name="cancelled_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.user",
            ),
        ),
        # only the texts of the states; nothing in the database
        migrations.AlterField(model_name="fgcount", name="state", field=STATE),
        migrations.AddIndex(
            model_name="fgcount", index=models.Index(fields=["cancelled_by"], name="ix_fgcnt_cancelled_by")
        ),
        migrations.AddConstraint(
            model_name="fgcount", constraint=_state("OPEN", "SUBMITTED", "APPROVED", "REJECTED", "CANCELLED")
        ),
        migrations.AddConstraint(model_name="fgcount", constraint=_submitted("OPEN", "CANCELLED")),
        migrations.AddConstraint(
            model_name="fgcount",
            constraint=models.CheckConstraint(
                condition=(
                    CANCELLED
                    & models.Q(
                        ("cancel_reason__isnull", False),
                        ("cancelled_at__isnull", False),
                        ("cancelled_by__isnull", False),
                    )
                )
                | (
                    ~CANCELLED
                    & models.Q(
                        ("cancel_reason__isnull", True),
                        ("cancelled_at__isnull", True),
                        ("cancelled_by__isnull", True),
                    )
                ),
                name="ck_fg_count_cancelled",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgcount",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("cancelled_by__isnull", True),
                    ("cancelled_by", models.F("created_by")),
                    _connector="OR",
                ),
                name="ck_fg_count_cancelled_by_starter",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgcount",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("cancel_reason__isnull", True),
                    models.Q(
                        models.Q(("cancel_reason", ""), _negated=True),
                        ("cancel_reason", Trim("cancel_reason")),
                        GreaterThanOrEqual(Length("cancel_reason"), 3),
                        LessThanOrEqual(Length("cancel_reason"), 500),
                    ),
                    _connector="OR",
                ),
                name="ck_fg_count_cancel_reason",
            ),
        ),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunSQL(sql=GUARD_SQL, reverse_sql=GUARD_REVERSE_SQL),
        migrations.RunSQL(sql=TRIGGERS_SQL, reverse_sql=TRIGGERS_REVERSE_SQL),
        migrations.RunPython(forward, refuse_while_used),
    ]
