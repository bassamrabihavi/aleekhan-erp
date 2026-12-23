"""Shared schema vocabulary of the PHASE_08 tables (``quality_*``).

Design: docs/discovery/PHASE_08_DISCOVERY.md section 5 (data table), section 6 (state machines). The texts and
limits mirror ``docs/api/planned/phase-08.yaml``. Product quantities are positive integers in the order unit
(PIECE / PAIR, DEC-058); limits of a characteristic are exact decimals; no float.
"""

from __future__ import annotations

from collections.abc import Sequence

from django.db import models
from django.db.models import CheckConstraint, Q
from django.db.models.functions import Length
from django.db.models.lookups import LessThanOrEqual

from platform_core.schema_common import min_length, trimmed_nonempty

DOC_NO_MAX = 32  # ncr_no / permit_no (number format: INTERIM, not part of the N8-6 answer: no pattern here)
UOM_TEXT_MAX = 16  # unit text of a characteristic / of the affected quantity (contract maxLength)
GRADE_TEXT_MAX = 64  # required grade exactly as written on the order (DEC-058)


class SubjectKind(models.TextChoices):
    MATERIAL = "MATERIAL", "Material"
    PRODUCT = "PRODUCT", "Product"


class CatalogueStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed (has no effect)"
    APPROVED = "APPROVED", "Approved by a second person (content frozen)"
    RETIRED = "RETIRED", "Retired"


class QualityRevisionStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    IN_REVIEW = "IN_REVIEW", "In review (content frozen)"
    APPROVED = "APPROVED", "Approved (immutable)"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer approved revision"
    RETIRED = "RETIRED", "Retired"


DECIDED_REVISION = [
    QualityRevisionStatus.APPROVED,
    QualityRevisionStatus.REJECTED,
    QualityRevisionStatus.SUPERSEDED,
    QualityRevisionStatus.RETIRED,
]


class DefectSeverity(models.TextChoices):
    """Class names of page 50; what each class means and allows is N8-2 (open)."""

    CRITICAL = "CRITICAL", "Critical"
    MAJOR = "MAJOR", "Major"
    MINOR = "MINOR", "Minor"


def text_len(field: str, low: int, high: int, *, null: bool = False) -> Q:
    """``field`` has between ``low`` and ``high`` characters (``high`` guards ``text`` columns only)."""
    q = Q(min_length(field, low)) & Q(LessThanOrEqual(Length(field), high))
    return Q(**{f"{field}__isnull": True}) | q if null else q


def filled(field: str, *, null: bool = False) -> Q:
    """Not empty and trimmed (codes, numbers, names)."""
    return Q(**{f"{field}__isnull": True}) | trimmed_nonempty(field) if null else trimmed_nonempty(field)


def all_set(*fields: str) -> Q:
    return Q(**{f"{f}__isnull": False for f in fields})


def all_null(*fields: str) -> Q:
    return Q(**{f"{f}__isnull": True for f in fields})


def set_exactly_when(name: str, when: Q, *fields: str) -> CheckConstraint:
    """``when`` <=> every field is set; otherwise every field is NULL (never half a decision)."""
    return CheckConstraint(condition=(when & all_set(*fields)) | (~when & all_null(*fields)), name=name)


def states(field: str, values: Sequence[str]) -> Q:
    return Q(**{f"{field}__in": list(values)})
