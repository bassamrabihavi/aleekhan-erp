"""Shared schema vocabulary of the PHASE_05 tables (planning_*, resource_*, workforce_*, maintenance_*).

Design: docs/discovery/DATA_TABLE.md "PHASE_05 / 05.1 additions" section 1 (05.2 physical choices in
docs/db/ERD.md section 10). Intervals are stored as two ``timestamptz`` columns ``start_at`` / ``end_at``
(or two ``date`` columns ``valid_from`` / ``valid_to``) read as half-open ``[start, end)``; the exclusion
constraints of migration 0047 build ``tstzrange`` / ``daterange`` from them (btree_gist, installed by 0008).
Minutes are ``numeric(14,4)`` with the unit in the column name; person and machine minutes are never one
column (TIME-02).
"""

from __future__ import annotations

from collections.abc import Sequence

from django.db import models
from django.db.models import CheckConstraint, F, Q

from platform_core.schema_common import in_values

CODE_PATTERN = r"^[A-Z][A-Z0-9_-]{1,31}$"  # line / calendar / machine / scenario codes (text, never a number)
CREW_PATTERN = r"^[A-Z][A-Z0-9_]{0,15}$"  # OpenAPI CalendarRotation.crew_code
SHIFT_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{0,15}$"
PROGRAM_CODE_PATTERN = r"^PG-[0-9]{4}-[0-9]{1,4}$"  # PG-<Jalali year>-<n> (DATA_TABLE PHASE_05 section 2)
# constraints PHASE_05 cannot verify (owner modules PHASE_06 / 07 / 08, supplier promise) - C-164, C-165,
# C-167
UNVERIFIED_CONSTRAINTS = ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS", "TOOL_PROMISE"]
# always unverified while their owner module does not exist (INV-05-20); a later phase relaxes this CHECK
ALWAYS_UNVERIFIED_IN_PHASE05 = ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS"]


def minutes() -> models.DecimalField:  # type: ignore[type-arg]
    """``numeric(14,4)``; NULL = unknown (no approved calendar / no published standard), 0 = zero."""
    return models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)


def quantity() -> models.DecimalField:  # type: ignore[type-arg]
    """Order-unit quantity ``numeric(18,6)`` (PIECE / PAIR, DEC-058); never summed across units."""
    return models.DecimalField(max_digits=18, decimal_places=6)


def half_open(start: str = "start_at", end: str = "end_at", *, end_nullable: bool = False) -> Q:
    """``start < end`` (``end`` NULL = open-ended when ``end_nullable``)."""
    q = Q(**{f"{start}__lt": F(end)})
    if end_nullable:
        q = Q(**{f"{end}__isnull": True}) | q
    return q


def interval_check(
    stem: str, start: str = "start_at", end: str = "end_at", *, end_nullable: bool = False
) -> CheckConstraint:
    return CheckConstraint(
        condition=half_open(start, end, end_nullable=end_nullable), name=f"ck_{stem}_interval"
    )


def nonneg_or_null(*fields: str) -> Q:
    q = Q()
    for f in fields:
        q &= Q(**{f"{f}__isnull": True}) | Q(**{f"{f}__gte": 0})
    return q


def status_check(stem: str, field: str, values: Sequence[str]) -> CheckConstraint:
    return CheckConstraint(condition=in_values(field, values), name=f"ck_{stem}_{field}")


def decided_by_other(
    stem: str, decided_states: Sequence[str], maker: str = "created_by", decider: str = "decided_by"
) -> CheckConstraint:
    """Maker != checker (DEC-032, INV-05-13): a decided row names its decider and time, and the decider is not
    the
    maker."""
    return CheckConstraint(
        condition=~Q(status__in=decided_states)
        | (
            Q(**{f"{decider}__isnull": False, f"{decider.removesuffix('_by')}_at__isnull": False})
            & Q(**{f"{maker}__isnull": False})
            & ~Q(**{decider: F(maker)})
        ),
        name=f"ck_{stem}_decided_by_other",
    )
