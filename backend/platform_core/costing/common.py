"""Shared schema vocabulary of the PHASE_10 tables (costing_*, hr_*, analytics_*).

Design: docs/discovery/PHASE_10_DISCOVERY.md sections 5 to 7; physical choices in docs/db/PHASE_10_TABLES.md.
Money is ``numeric(24,4)`` in rial, never a float. Every money column name contains ``amount`` or ``price``
and every pay column name contains ``salary``, so ``engine.redaction.is_sensitive_key`` knows it (P10-C16).
Validity periods are two ``date`` columns read as half-open ``[effective_from, effective_to)``, NULL = open;
``valid_until`` / ``review_due`` are the last valid day (inclusive).
"""

from __future__ import annotations

from collections.abc import Sequence

from django.db import models
from django.db.models import CheckConstraint, F, Q
from django.db.models.functions import Now

from platform_core.engineering.models import _user_fk
from platform_core.schema_common import min_length


def money(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    """Rial ``numeric(24,4)``; NULL = unknown, never 0 for a missing input (INV-10-06)."""
    return models.DecimalField(max_digits=24, decimal_places=4, null=null, blank=null)


def quantity(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=24, decimal_places=6, null=null, blank=null)


class CreatedColumns(models.Model):
    """Audit columns of an append-only row: it is never updated, so it has no updater and no version."""

    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk(null=False)

    class Meta:
        abstract = True


def set_exactly_in(stem: str, name: str, states: Sequence[str], *fields: str) -> CheckConstraint:
    """``fields`` are all set in ``states`` and all NULL in every other state."""
    return CheckConstraint(
        condition=(Q(status__in=list(states)) & Q(**{f"{f}__isnull": False for f in fields}))
        | (~Q(status__in=list(states)) & Q(**{f"{f}__isnull": True for f in fields})),
        name=f"ck_{stem}_{name}",
    )


def text_required_in(
    stem: str, name: str, states: Sequence[str], field: str, state_field: str = "status"
) -> CheckConstraint:
    return CheckConstraint(
        condition=~Q(**{f"{state_field}__in": list(states)}) | Q(min_length(field, 1)),
        name=f"ck_{stem}_{name}",
    )


def undecided_is_empty(stem: str, open_states: Sequence[str]) -> CheckConstraint:
    """A row that is not decided yet names no decider (the pair of ``planning.common.decided_by_other``)."""
    return CheckConstraint(
        condition=~Q(status__in=list(open_states)) | Q(decided_by__isnull=True, decided_at__isnull=True),
        name=f"ck_{stem}_undecided_empty",
    )


def not_by(stem: str, actor: str, author: str) -> CheckConstraint:
    """``actor`` is another person than ``author``. NULL proves nothing: the engine always sets the author."""
    return CheckConstraint(
        condition=Q(**{f"{actor}__isnull": True})
        | Q(**{f"{author}__isnull": True})
        | ~Q(**{actor: F(author)}),
        name=f"ck_{stem}_{actor}_not_{author.removesuffix('_by')}",
    )


def last_day_check(stem: str, first: str, last: str) -> CheckConstraint:
    """Inclusive last day on or after the first one; NULL = no end known."""
    return CheckConstraint(
        condition=Q(**{f"{last}__isnull": True}) | Q(**{f"{last}__gte": F(first)}), name=f"ck_{stem}_{last}"
    )
