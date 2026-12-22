"""Shared schema vocabulary of the PHASE_11 tables (rules, form layouts, dynamic fields, AI, monitoring).

Design: docs/discovery/PHASE_11_DISCOVERY.md sections 5 / 6, physical choices in docs/db/PHASE_11_ERD.md. The
triggers named here are in migration 1102 (temporary name). Every PHASE_11 decision except DEC-023 and N11-5
is open: nothing in these tables grants a right, contains a rule, or sets a price, limit or retention period.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint

from platform_core.engineering.models import _audit_indexes, _json_array, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import in_values, min_length, trimmed_nonempty

UOM_MAX = 32  # contract RuleInput.uom


class ConfigRevisionStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    IN_REVIEW = "IN_REVIEW", "Waiting for the second person"
    APPROVED = "APPROVED", "Approved, not yet published"
    PUBLISHED = "PUBLISHED", "Published"
    SUPERSEDED = "SUPERSEDED", "Replaced by a later publication (stays readable and unchanged)"
    REJECTED = "REJECTED", "Rejected"


_S = ConfigRevisionStatus
RELEASED = [_S.PUBLISHED, _S.SUPERSEDED]


def pair_check(stem: str, name: str, *fields: str) -> CheckConstraint:
    """All of ``fields`` are NULL or none is."""
    return CheckConstraint(
        condition=Q(**{f"{f}__isnull": True for f in fields}) | Q(**{f"{f}__isnull": False for f in fields}),
        name=f"ck_{stem}_{name}",
    )


class ConfigRevision(AuditColumns):
    """Revision pattern of rules and form layouts.

    Content is editable only in DRAFT. ``author_ids`` is written by the trigger only: everybody who created,
    edited or submitted the draft; none of them may decide it. For a rule the authors of its golden cases
    count too, and no author may publish it either, the owner included (employer, 2026-12-22). A rollback is
    a **new** revision with ``restored_from`` and the same content; it may start as PUBLISHED (one person,
    content approved before) or as IN_REVIEW (a second person decides again): that part of N11-3 is open.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision_no = models.IntegerField()
    effective_from = models.DateTimeField()
    status = models.CharField(max_length=12, choices=_S.choices, db_default=_S.DRAFT)
    reason = models.CharField(max_length=500)
    author_ids = models.JSONField(default=list)  # user ids as text, trigger-maintained
    restored_from = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()  # contract ``approved_by`` when the status is not REJECTED
    decided_at = models.DateTimeField(null=True, blank=True)
    published_by = _user_fk()
    published_at = models.DateTimeField(null=True, blank=True)  # set by the trigger
    superseded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


def revision_constraints(stem: str, owner: str) -> list[models.BaseConstraint]:
    restored = Q(restored_from__isnull=False)
    return [
        UniqueConstraint(fields=[owner, "revision_no"], name=f"uq_{stem}_no"),
        CheckConstraint(condition=Q(revision_no__gte=1), name=f"ck_{stem}_no_pos"),
        status_check(stem, "status", _S.values),
        CheckConstraint(condition=trimmed_nonempty("reason"), name=f"ck_{stem}_reason"),
        CheckConstraint(condition=Q(created_by__isnull=False), name=f"ck_{stem}_author"),
        CheckConstraint(condition=_json_array("author_ids"), name=f"ck_{stem}_author_ids"),
        CheckConstraint(condition=~Q(restored_from=F("id")), name=f"ck_{stem}_not_own_source"),
        pair_check(stem, "submitted_pair", "submitted_by", "submitted_at"),
        pair_check(stem, "decided_pair", "decided_by", "decided_at"),
        pair_check(stem, "published_pair", "published_by", "published_at"),
        # a draft carries no decision; a rollback never starts as a draft
        CheckConstraint(
            condition=~Q(status=_S.DRAFT)
            | Q(
                submitted_at__isnull=True,
                decided_at__isnull=True,
                published_at__isnull=True,
                restored_from__isnull=True,
            ),
            name=f"ck_{stem}_draft_open",
        ),
        CheckConstraint(
            condition=Q(status=_S.DRAFT) | restored | Q(submitted_at__isnull=False),
            name=f"ck_{stem}_submitted",
        ),
        CheckConstraint(
            condition=~Q(status=_S.IN_REVIEW) | Q(submitted_at__isnull=False, decided_at__isnull=True),
            name=f"ck_{stem}_in_review",
        ),
        CheckConstraint(
            condition=~in_values("status", [_S.APPROVED, _S.REJECTED]) | Q(decided_at__isnull=False),
            name=f"ck_{stem}_decided",
        ),
        # DEC-032: the decider is not the author (the trigger extends this to every editor and the submitter)
        CheckConstraint(
            condition=Q(decided_by__isnull=True) | ~Q(decided_by=F("created_by")),
            name=f"ck_{stem}_decided_by_other",
        ),
        CheckConstraint(
            condition=(
                in_values("status", RELEASED)
                & Q(published_at__isnull=False)
                & (Q(decided_at__isnull=False) | restored)
            )
            | (~in_values("status", RELEASED) & Q(published_at__isnull=True)),
            name=f"ck_{stem}_published",
        ),
        # never in the past: results and records made before the publication are untouched (P11-INV-01 / -11)
        CheckConstraint(
            condition=Q(published_at__isnull=True) | Q(effective_from__gte=F("published_at")),
            name=f"ck_{stem}_not_backdated",
        ),
        CheckConstraint(
            condition=(Q(status=_S.SUPERSEDED) & Q(superseded_at__isnull=False))
            | (~Q(status=_S.SUPERSEDED) & Q(superseded_at__isnull=True)),
            name=f"ck_{stem}_superseded",
        ),
        _row_version(stem),
    ]


def revision_indexes(short: str) -> list[models.Index]:
    return [
        models.Index(fields=["restored_from"], name=f"ix_{short}_restored_from"),
        models.Index(fields=["submitted_by"], name=f"ix_{short}_submitted_by"),
        models.Index(fields=["decided_by"], name=f"ix_{short}_decided_by"),
        models.Index(fields=["published_by"], name=f"ix_{short}_published_by"),
        models.Index(fields=["status"], name=f"ix_{short}_status"),
        *_audit_indexes(short),
    ]


def reason_check(stem: str, field: str = "reason") -> CheckConstraint:
    """Mandatory justification of at least 3 characters (contract ``ReasonRequest``)."""
    return CheckConstraint(
        condition=trimmed_nonempty(field) & Q(min_length(field, 3)), name=f"ck_{stem}_{field}"
    )
