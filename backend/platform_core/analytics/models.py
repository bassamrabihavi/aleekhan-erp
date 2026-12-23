"""Analytics tables (PHASE_10 / 10.2): metric dictionary, immutable snapshots and lineage.

Design: docs/discovery/PHASE_10_DISCOVERY.md sections 5 to 7 (INV-10-12 .. -14), docs/db/PHASE_10_TABLES.md.
No metric is seeded (P10-D7 open). A changed formula is a new revision; a snapshot keeps the revision it was
computed with. No pay, rate, estimate or quote table is a source (INV-10-07, 1002), also with the
PROVISIONAL threshold of P10-D8: which groups are small can change.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.costing.common import (
    CreatedColumns,
    not_by,
    quantity,
    set_exactly_in,
    text_required_in,
    undecided_is_empty,
)
from platform_core.engineering.models import _audit_indexes, _fk, _json_array, _row_version, _user_fk
from platform_core.models import _json_is_object
from platform_core.planning.common import decided_by_other, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    ENTITY_TYPE_PATTERN,
    SHA256_PATTERN,
    SYSTEM_KEY_PATTERN,
    trimmed_nonempty,
)


class Metric(CreatedColumns):
    """Stable identity of a metric; everything that can change is in its revisions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64)

    class Meta:
        db_table = "analytics_metric"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_analytics_metric_code"),
            CheckConstraint(condition=Q(code__regex=SYSTEM_KEY_PATTERN), name="ck_analytics_metric_code"),
        ]
        indexes = [models.Index(fields=["created_by"], name="ix_anmet_created_by")]


class MetricStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    PUBLISHED = "PUBLISHED", "Published"
    RETIRED = "RETIRED", "Retired"


METRIC_DECIDED = [
    MetricStatus.APPROVED,
    MetricStatus.REJECTED,
    MetricStatus.PUBLISHED,
    MetricStatus.RETIRED,
]
METRIC_PUBLISHED = [MetricStatus.PUBLISHED, MetricStatus.RETIRED]


class MetricRevision(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metric = _fk("platform_core.Metric")
    revision_no = models.IntegerField()
    name_fa = models.CharField(max_length=128)
    formula_key = models.CharField(max_length=64)
    formula_text = models.TextField()
    unit = models.CharField(max_length=64)
    required_sources = models.JSONField(default=list)
    allowed_dimensions = models.JSONField(default=list)
    owner_unit = models.CharField(max_length=128)
    status = models.CharField(max_length=10, choices=MetricStatus.choices, db_default=MetricStatus.PROPOSED)
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, db_default="")
    published_by = _user_fk()
    published_at = models.DateTimeField(null=True, blank=True)
    retired_by = _user_fk()
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "analytics_metric_revision"
        constraints = [
            UniqueConstraint(fields=["metric", "revision_no"], name="uq_analytics_metric_revision_no"),
            UniqueConstraint(
                fields=["metric"],
                condition=Q(status=MetricStatus.PUBLISHED),
                name="uq_analytics_metric_revision_one_published",
            ),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_analytics_metric_revision_no_pos"),
            CheckConstraint(
                condition=trimmed_nonempty("name_fa")
                & trimmed_nonempty("formula_text")
                & trimmed_nonempty("unit")
                & trimmed_nonempty("owner_unit"),
                name="ck_analytics_metric_revision_texts",
            ),
            CheckConstraint(
                condition=Q(formula_key__regex=SYSTEM_KEY_PATTERN),
                name="ck_analytics_metric_revision_formula_key",
            ),
            CheckConstraint(
                condition=_json_array("required_sources") & _json_array("allowed_dimensions"),
                name="ck_analytics_metric_revision_arrays",
            ),
            status_check("analytics_metric_revision", "status", MetricStatus.values),
            decided_by_other("analytics_metric_revision", METRIC_DECIDED, maker="proposed_by"),
            not_by("analytics_metric_revision", "decided_by", "created_by"),
            undecided_is_empty("analytics_metric_revision", [MetricStatus.PROPOSED]),
            text_required_in("analytics_metric_revision", "decision_note", METRIC_DECIDED, "decision_note"),
            set_exactly_in(
                "analytics_metric_revision",
                "published_pair",
                METRIC_PUBLISHED,
                "published_by",
                "published_at",
            ),
            set_exactly_in(
                "analytics_metric_revision",
                "retired_pair",
                [MetricStatus.RETIRED],
                "retired_by",
                "retired_at",
            ),
            _row_version("analytics_metric_revision"),
        ]
        indexes = [
            models.Index(fields=["proposed_by"], name="ix_anrev_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_anrev_decided_by"),
            models.Index(fields=["published_by"], name="ix_anrev_published_by"),
            models.Index(fields=["retired_by"], name="ix_anrev_retired_by"),
            *_audit_indexes("anrev"),
        ]


class MetricState(models.TextChoices):
    OK = "OK", "Known and fresh"
    STALE = "STALE", "A source is stale"
    UNAVAILABLE = "UNAVAILABLE", "No source"
    NOT_APPROVED = "NOT_APPROVED", "A needed rule is not approved"


class MetricSnapshot(models.Model):
    """One value of one published revision for one period and one combination of dimension values.
    ``lineage_count`` is declared with the row; 1002 checks it at commit, so no lineage row can be left out or
    added later. Written by the engine or a job, hence no user column."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metric_revision = _fk("platform_core.MetricRevision")
    dimensions = models.JSONField(default=dict)  # {dimension: value}, keys from allowed_dimensions
    period_from = models.DateField()
    period_to = models.DateField()
    value = quantity(null=True)
    state = models.CharField(max_length=12, choices=MetricState.choices)
    coverage_known = models.IntegerField()
    coverage_total = models.IntegerField()
    source_watermarks = models.JSONField(default=list)
    input_hash = models.CharField(max_length=64)
    lineage_count = models.IntegerField()
    computed_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "analytics_metric_snapshot"
        constraints = [
            CheckConstraint(
                condition=_json_is_object("dimensions"), name="ck_analytics_metric_snapshot_dimensions"
            ),
            CheckConstraint(
                condition=Q(period_to__gte=F("period_from")), name="ck_analytics_metric_snapshot_period"
            ),
            status_check("analytics_metric_snapshot", "state", MetricState.values),
            CheckConstraint(
                condition=Q(value__isnull=False, state=MetricState.OK)
                | (Q(value__isnull=True) & ~Q(state=MetricState.OK)),
                name="ck_analytics_metric_snapshot_value_iff_ok",
            ),
            CheckConstraint(
                condition=Q(coverage_known__gte=0, coverage_total__gte=F("coverage_known")),
                name="ck_analytics_metric_snapshot_coverage",
            ),
            CheckConstraint(
                condition=_json_array("source_watermarks"), name="ck_analytics_metric_snapshot_watermarks"
            ),
            CheckConstraint(
                condition=Q(input_hash__regex=SHA256_PATTERN), name="ck_analytics_metric_snapshot_input_hash"
            ),
            CheckConstraint(
                condition=Q(lineage_count__gte=0), name="ck_analytics_metric_snapshot_lineage_nonneg"
            ),
            # INV-10-14: a shown value can always be opened down to at least one source row
            CheckConstraint(
                condition=~Q(state=MetricState.OK) | Q(lineage_count__gte=1),
                name="ck_analytics_metric_snapshot_ok_has_lineage",
            ),
        ]
        indexes = [
            models.Index(
                fields=["metric_revision", "period_from", "period_to", "computed_at"], name="ix_ansnap_period"
            )
        ]

    def __str__(self) -> str:
        return f"metric snapshot {self.pk} [{self.state}]"


class MetricLineage(models.Model):
    """``source_type`` is the name of the source table, ``source_id`` its row."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    snapshot = _fk("platform_core.MetricSnapshot")
    seq = models.IntegerField()
    source_type = models.CharField(max_length=64)
    source_id = models.UUIDField()
    contribution = quantity()

    class Meta:
        db_table = "analytics_metric_lineage"
        constraints = [
            UniqueConstraint(fields=["snapshot", "seq"], name="uq_analytics_metric_lineage_seq"),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_analytics_metric_lineage_seq_pos"),
            CheckConstraint(
                condition=Q(source_type__regex=ENTITY_TYPE_PATTERN),
                name="ck_analytics_metric_lineage_source_type",
            ),
        ]
        indexes = [models.Index(fields=["source_type", "source_id"], name="ix_anlin_source")]

    def __str__(self) -> str:
        return f"{self.snapshot_id} #{self.seq}"
