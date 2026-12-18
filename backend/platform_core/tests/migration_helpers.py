"""TEST-ONLY helpers shared by the migration reverse/forward tests.

``platform_number_counter`` refuses DELETE and TRUNCATE (trigger ``trg_platform_number_counter_guard``, 0025),
so the transactional flush of earlier ``transaction=True`` tests in the same run keeps their counter rows.
Migrations 0034 (03.3) and 0043 (04.3) widen the ``ck_number_counter_kind`` CHECK; reversing either one is
refused by PostgreSQL (check_violation) while a row of one of its kinds exists - by design. A test that steps
the throw-away test database below one of them removes the synthetic rows of the kinds the target migration
does not know first. The kind lists are read from the frozen migration constants (no copy to drift)."""

from __future__ import annotations

from importlib import import_module

from django.conf import settings
from django.db import connection

from platform_core.tests.conftest import assert_throwaway_test_db

APP = "platform_core"
_n34 = import_module("platform_core.migrations.0034_phase03_engine_numbers")
_n43 = import_module("platform_core.migrations.0043_phase04_engine_guards")

# (migration number that added the kinds, kinds it added) - ascending
COUNTER_KINDS_ADDED: tuple[tuple[int, tuple[str, ...]], ...] = (
    (34, tuple(k for k in _n34.NEW_KINDS if k not in _n34.OLD_KINDS)),
    (43, tuple(k for k in _n43.NEW_KINDS if k not in _n43.OLD_KINDS)),
)
# every kind added after the PHASE_02 base CHECK (0025)
ALL_ADDED_COUNTER_KINDS: list[str] = [k for _n, kinds in COUNTER_KINDS_ADDED for k in kinds]


def counter_kinds_unknown_to(target: tuple[str, str]) -> list[str]:
    """The counter kinds added by migrations applied after ``target`` (``(app, "00NN_name")``)."""
    app, name = target
    if app != APP:
        raise ValueError(f"unexpected app {app!r}")
    number = int(name.split("_", 1)[0])
    return [k for n, kinds in COUNTER_KINDS_ADDED if n > number for k in kinds]


def drop_counter_rows_of_kinds(kinds: list[str]) -> None:
    """TEST-ONLY: delete the synthetic counter rows of ``kinds`` on the throw-away test database (the
    DELETE guard trigger is disabled for this statement only and always re-enabled)."""
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    if not kinds:
        return
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_number_counter DISABLE TRIGGER trg_platform_number_counter_guard")
        try:
            cur.execute("DELETE FROM platform_number_counter WHERE kind = ANY(%s)", [list(kinds)])
        finally:
            cur.execute(
                "ALTER TABLE platform_number_counter ENABLE TRIGGER trg_platform_number_counter_guard"
            )


def drop_counter_rows_unknown_to(target: tuple[str, str]) -> None:
    """Call before migrating backwards to ``target``: removes the rows whose kind its CHECK would refuse."""
    drop_counter_rows_of_kinds(counter_kinds_unknown_to(target))


def drop_all_added_kind_counters() -> None:
    """Removes the rows of every kind added by 0034 and 0043 (safe for any reverse target down to 0025)."""
    drop_counter_rows_of_kinds(ALL_ADDED_COUNTER_KINDS)
