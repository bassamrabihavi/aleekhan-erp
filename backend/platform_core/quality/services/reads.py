"""Reads of the quality records for 08.4: permission first, record scope (404 / not in the list), checked
paging (400 for a wrong ``limit`` or ``offset``, as REV-0635). They return model rows, which the API
renders."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Final

from django.db import models

from platform_core.authz.policy import Caller, RecordScope, can, require_permission, require_record
from platform_core.engine.errors import NotFound

from .. import inputs
from ..common import CatalogueStatus, QualityRevisionStatus
from ..lot_models import QualityLotInspection
from ..models import (
    CapaState,
    DefectReportStatus,
    DeviationState,
    NcrState,
    QualityCapaAction,
    QualityDefect,
    QualityDefectReport,
    QualityDeviationPermit,
    QualityGrade,
    QualityNcr,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecRevision,
)
from ..product_models import (
    BlockedGoodsState,
    InspectionStatus,
    ProductHoldStatus,
    QualityBlockedGoodsDisposition,
    QualityDisposition,
    QualityInspection,
    QualityProductHold,
    QualityReleaseRecord,
    QualityReturnReinspection,
    ReinspectionState,
    ReleaseState,
)
from ..refusals import R8, refuse

MAX_LIMIT: Final = 100


@dataclass(frozen=True)
class _Read:
    model: type[models.Model]
    permission: str
    state: str = ""  # state column, "" = none
    states: Collection[str] = ()
    owner: str = ""  # column of the person who counts as owner for a grant of mode OWN
    made: str = "created_at"


READS: Final[dict[str, _Read]] = {
    "grade": _Read(QualityGrade, "quality.grade.read", "status", CatalogueStatus.values),
    "spec": _Read(QualitySpec, "quality.spec.read"),
    "spec_revision": _Read(QualitySpecRevision, "quality.spec.read", "status", QualityRevisionStatus.values),
    "sample_plan": _Read(QualitySamplePlan, "quality.sample_plan.read"),
    "sample_plan_revision": _Read(
        QualitySamplePlanRevision, "quality.sample_plan.read", "status", QualityRevisionStatus.values
    ),
    "defect": _Read(QualityDefect, "quality.defect.read", "status", CatalogueStatus.values),
    # an operator sees only his own reports (contract listDefectReports)
    "defect_report": _Read(
        QualityDefectReport,
        "quality.defect_report.read",
        "status",
        DefectReportStatus.values,
        "created_by_id",
    ),
    "ncr": _Read(QualityNcr, "quality.ncr.read", "state", NcrState.values),
    "capa_action": _Read(QualityCapaAction, "quality.ncr.read", "state", CapaState.values, "owner_id"),
    "deviation_permit": _Read(
        QualityDeviationPermit, "quality.deviation.read", "state", DeviationState.values
    ),
    "inspection": _Read(QualityInspection, "quality.inspection.read", "status", InspectionStatus.values),
    "lot_inspection": _Read(
        QualityLotInspection, "quality.inspection.read", "status", InspectionStatus.values
    ),
    "disposition": _Read(QualityDisposition, "quality.inspection.read", made="decided_at"),
    "release_record": _Read(
        QualityReleaseRecord, "quality.release_status.read", "state", ReleaseState.values
    ),
    "product_hold": _Read(
        QualityProductHold, "quality.product_hold.read", "status", ProductHoldStatus.values
    ),
    "return_reinspection": _Read(
        QualityReturnReinspection, "quality.inspection.read", "state", ReinspectionState.values
    ),
    "blocked_goods": _Read(
        QualityBlockedGoodsDisposition, "quality.release_status.read", "state", BlockedGoodsState.values
    ),
}


def get_record(caller: Caller, kind: str, record_id: Any) -> Any:
    read = READS[kind]
    require_permission(caller, read.permission)
    obj = read.model._default_manager.filter(pk=inputs.ident(record_id, "id")).first()
    if obj is None:
        raise NotFound()
    owners = frozenset({getattr(obj, read.owner)}) if read.owner else frozenset()
    require_record(caller, read.permission, RecordScope(owners=owners))
    return obj


def visible(caller: Caller, kind: str) -> models.QuerySet[Any]:
    """Every record of this kind that :func:`get_record` would return one by one (403 without the
    permission, empty outside the scope, only the own records with a grant of mode OWN). Not ordered; the
    API filters and pages it with its cursor."""
    read = READS[kind]
    require_permission(caller, read.permission)
    rows = read.model._default_manager.all()
    if can(caller, read.permission, RecordScope()):
        return rows
    if read.owner and can(caller, read.permission, RecordScope(owners=frozenset({caller.user_id}))):
        return rows.filter(**{read.owner: caller.user_id})
    return rows.none()


def list_records(
    caller: Caller, kind: str, *, state: Any = None, limit: Any = 50, offset: Any = 0
) -> list[Any]:
    """Newest first. The list shows exactly what :func:`get_record` would return one by one."""
    read = READS[kind]
    rows = visible(caller, kind)
    size = inputs.integer(limit, "limit")
    if size > MAX_LIMIT:
        refuse(R8.INVALID, field="limit", detail=f"limit is at most {MAX_LIMIT}")
    start = inputs.integer(offset, "offset", low=0)
    if state is not None:
        if not read.state:
            refuse(R8.INVALID, field="state", detail="these records have no state")
        rows = rows.filter(**{read.state: inputs.choice(state, "state", read.states)})
    return list(rows.order_by(f"-{read.made}", "-pk")[start : start + size])
