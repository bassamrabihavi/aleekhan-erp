"""Engineering change requests (ECR; PHASE_03 / 03.3; STATE_TRANSITIONS 6.6, ENG-03).

create    -> DRAFT          engineering.change.request; the target is an approved thing (revision APPROVED,
                            package APPROVED / RELEASED, DXF CURRENT_APPROVED); one open ECR per target
submit    DRAFT -> SUBMITTED   the impact is computed by the engine and frozen with the request: packages and
                            open fabrication requests that reference the target (counts); material and WIP
                            impact are NOT_AVAILABLE_IN_PHASE_03; the "at risk" count is not defined
                            (DEC-067 OPEN -> marked RULE_NOT_APPROVED, never guessed)
withdraw  DRAFT|SUBMITTED -> WITHDRAWN   requester side, reason
decide    SUBMITTED -> APPROVED | REJECTED (reason)   engineering.change.decide (fresh MFA, BA), decider !=
                            requester
implement APPROVED -> IMPLEMENTED   only by the approval of the new revision of the target (``tools``)
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work

from . import machines
from .common import (
    authorize,
    check_version,
    edge,
    lock,
    next_number,
    not_maker,
    optional_text,
    reason_text,
    record,
    via_role,
)
from .models import (
    ECR_OPEN,
    FABRICATION_CLOSED,
    ClicheRevision,
    DieRevision,
    DxfArtifact,
    DxfArtifactStatus,
    EcrStatus,
    EcrTargetKind,
    EngineeringChangeRequest,
    JigRevision,
    PackageItem,
    PackageStatus,
    RevisionStatus,
    SkivingRevision,
    TechnicalPackage,
    ToolFabricationRequest,
)
from .refusals import REASON_DECISION, Reason, refuse

REQUEST: Final = "engineering.change.request"
DECIDE: Final = "engineering.change.decide"
ECR: Final = "engineering.change"
NOT_AVAILABLE: Final = "NOT_AVAILABLE_IN_PHASE_03"
_REVISION_TARGETS: Final[dict[str, tuple[Any, str]]] = {
    EcrTargetKind.DIE_REVISION: (DieRevision, "die_revision"),
    EcrTargetKind.CLICHE_REVISION: (ClicheRevision, "cliche_revision"),
    EcrTargetKind.JIG_REVISION: (JigRevision, "jig_revision"),
    EcrTargetKind.SKIVING_REVISION: (SkivingRevision, "skiving_revision"),
}


def at_risk_count(*_args: Any) -> int:
    """DEC-067 (OPEN): what counts as "at risk" is not decided; the engine never computes it."""
    refuse(
        Reason.AT_RISK_NOT_DECIDED, field="impact.at_risk", detail="the at-risk definition is open (DEC-067)"
    )


def _target_status_ok(kind: str, target_id: uuid.UUID) -> bool:
    if kind in _REVISION_TARGETS:
        model, _ = _REVISION_TARGETS[EcrTargetKind(kind)]
        st = model.objects.filter(pk=target_id).values_list("status", flat=True).first()
        if st is None:
            raise NotFound()
        return bool(st == RevisionStatus.APPROVED)
    if kind == EcrTargetKind.TECHNICAL_PACKAGE:
        st = TechnicalPackage.objects.filter(pk=target_id).values_list("status", flat=True).first()
        if st is None:
            raise NotFound()
        return st in (PackageStatus.APPROVED, PackageStatus.RELEASED)
    st = DxfArtifact.objects.filter(pk=target_id).values_list("status", flat=True).first()
    if st is None:
        raise NotFound()
    return bool(st == DxfArtifactStatus.CURRENT_APPROVED)


def impact_of(kind: str, target_id: uuid.UUID) -> dict[str, Any]:
    """Counts only (frozen with the ECR at submit)."""
    if kind in _REVISION_TARGETS:
        _, fk = _REVISION_TARGETS[EcrTargetKind(kind)]
        packages = PackageItem.objects.filter(**{fk: target_id}).values("package_id").distinct().count()
        fabrication = (
            ToolFabricationRequest.objects.filter(**{fk: target_id})
            .exclude(status__in=FABRICATION_CLOSED)
            .count()
        )
    elif kind == EcrTargetKind.DXF_ARTIFACT:
        packages = (
            PackageItem.objects.filter(dxf_artifact_id=target_id).values("package_id").distinct().count()
        )
        fabrication = 0
    else:
        packages = 1
        fabrication = 0
    return {
        "packages": packages,
        "open_fabrication_requests": fabrication,
        "material": NOT_AVAILABLE,
        "wip": NOT_AVAILABLE,
        "at_risk": {"status": "RULE_NOT_APPROVED", "decision": REASON_DECISION[Reason.AT_RISK_NOT_DECIDED]},
    }


def _write(uow: UnitOfWork, verb: str, event: str, e: EngineeringChangeRequest, **kw: Any) -> None:
    record(
        uow,
        action=f"{ECR}.{verb}",
        resource_type=ECR,
        obj=e,
        event=f"{ECR}.{event}",
        payload={"id": str(e.pk), "change_no": e.change_no, "target_kind": e.target_kind, "status": e.status},
        after={"status": e.status},
        **kw,
    )


def create_change_request(
    caller: Caller,
    *,
    target_kind: str,
    target_id: uuid.UUID,
    reason: str,
    proposed_effectivity: str = "",
    request_id: uuid.UUID | None = None,
) -> EngineeringChangeRequest:
    authorize(caller, REQUEST)
    if target_kind not in EcrTargetKind.values:
        refuse(Reason.INVALID, field="target_kind")
    text = reason_text(reason)
    effectivity = optional_text(proposed_effectivity, max_len=2000, field="proposed_effectivity")
    if not _target_status_ok(target_kind, target_id):
        refuse(Reason.CHANGE_TARGET_NOT_APPROVED, field="target_id")
    with unit_of_work(caller.context(request_id)) as uow:
        if EngineeringChangeRequest.objects.filter(
            Q(target_kind=target_kind, target_id=target_id, status__in=ECR_OPEN)
        ).exists():
            refuse(Reason.OPEN_CHANGE_EXISTS, field="target_id")
        with db_rules():
            e = EngineeringChangeRequest.objects.create(
                change_no=next_number("eng_change"),
                target_kind=target_kind,
                target_id=target_id,
                reason=text,
                proposed_effectivity=effectivity,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        e.refresh_from_db()
        _write(uow, "create", "created", e)
    return e


def submit_change_request(
    caller: Caller, ecr_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> EngineeringChangeRequest:
    authorize(caller, REQUEST)
    with unit_of_work(caller.context(request_id)) as uow:
        e = lock(EngineeringChangeRequest, ecr_id)
        check_version(e, expected_version)
        edge(machines.CHANGE, e.status, EcrStatus.SUBMITTED)
        impact = impact_of(e.target_kind, e.target_id)
        EngineeringChangeRequest.objects.filter(pk=e.pk).update(
            status=EcrStatus.SUBMITTED, impact=impact, submitted_at=Now(), updated_by_id=caller.user_id
        )
        e.refresh_from_db()
        _write(
            uow,
            "submit",
            "submitted",
            e,
            before={"status": "DRAFT"},
            scope={
                "packages": impact["packages"],
                "open_fabrication_requests": impact["open_fabrication_requests"],
            },
        )
    return e


def withdraw_change_request(
    caller: Caller,
    ecr_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> EngineeringChangeRequest:
    authorize(caller, REQUEST)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        e = lock(EngineeringChangeRequest, ecr_id)
        check_version(e, expected_version)
        before = e.status
        edge(machines.CHANGE, e.status, EcrStatus.WITHDRAWN)
        EngineeringChangeRequest.objects.filter(pk=e.pk).update(
            status=EcrStatus.WITHDRAWN, decision_reason=text, updated_by_id=caller.user_id
        )
        e.refresh_from_db()
        _write(uow, "withdraw", "withdrawn", e, before={"status": before}, reason=text)
    return e


def decide_change_request(
    caller: Caller,
    ecr_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> EngineeringChangeRequest:
    decision = authorize(caller, DECIDE)
    text = reason_text(reason) if not approve else optional_text(reason, max_len=1000, field="reason")
    target = EcrStatus.APPROVED if approve else EcrStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        e = lock(EngineeringChangeRequest, ecr_id)
        check_version(e, expected_version)
        not_maker(caller, e.created_by_id, Reason.DECIDER_IS_REQUESTER, field="change_request")
        edge(machines.CHANGE, e.status, target)
        with db_rules():
            EngineeringChangeRequest.objects.filter(pk=e.pk).update(
                status=target,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                decision_reason=text,
                updated_by_id=caller.user_id,
            )
        e.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            e,
            before={"status": "SUBMITTED"},
            reason=text,
            scope=via_role(decision),
        )
    return e
