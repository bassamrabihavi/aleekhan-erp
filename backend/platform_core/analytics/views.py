"""Rows of the analytics tables in the shape of ``docs/api/phase10-planned.yaml``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from platform_core.costing.views import _head, _id, _iso, dec

from .models import MetricLineage, MetricRevision, MetricSnapshot


def metric_revision(r: MetricRevision) -> dict[str, Any]:
    return {
        **_head(r),
        "metric_code": r.metric.code,
        "name_fa": r.name_fa,
        "revision_no": r.revision_no,
        "formula_key": r.formula_key,
        "formula_text": r.formula_text,
        "unit": r.unit,
        "required_sources": list(r.required_sources),
        "allowed_dimensions": list(r.allowed_dimensions),
        "owner_unit": r.owner_unit,
        "status": r.status,
        "proposed_by": str(r.proposed_by_id),
        "decided_by": _id(r.decided_by_id),
        "decided_at": _iso(r.decided_at),
    }


def metric_value(r: MetricRevision, s: MetricSnapshot, dimensions: Sequence[str]) -> dict[str, Any]:
    return {
        "snapshot_id": str(s.pk),
        "metric_code": r.metric.code,
        "revision_no": r.revision_no,
        "period_from": _iso(s.period_from),
        "period_to": _iso(s.period_to),
        "state": s.state,
        "coverage_known": s.coverage_known,
        "coverage_total": s.coverage_total,
        "source_watermarks": s.source_watermarks,
        "computed_at": _iso(s.computed_at),
        "input_hash": s.input_hash,
        "points": [{"dimension_values": [s.dimensions[d] for d in dimensions], "value": dec(s.value)}],
    }


def lineage_row(r: MetricLineage) -> dict[str, Any]:
    return {
        "source_type": r.source_type,
        "source_id": str(r.source_id),
        "contribution": dec(r.contribution),
    }
