"""PHASE_08 read models (``docs/api/planned/phase-08.yaml``, step 08.4). Every function renders a whole page:
rows that belong to the records are read once per page.

An unknown value is ``null``. References that need PHASE_07 (batch, submission, inspection) are ``null``,
because these records cannot name one yet. ``content_editors`` is not in the contract and is not shown."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Any

from django.db.models import Q

from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import db_now
from platform_core.quality.models import (
    CapaState,
    DeviationState,
    EvidenceStage,
    QualityCapaAction,
    QualityCapaCheck,
    QualityDefect,
    QualityDefectReport,
    QualityDefectReportEvidence,
    QualityDeviationPermit,
    QualityDeviationPermitApproval,
    QualityGrade,
    QualityNcr,
    QualityNcrDefect,
    QualityNcrEvidence,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySamplePlanRule,
    QualitySpec,
    QualitySpecCharacteristic,
    QualitySpecGradeCriterion,
    QualitySpecRevision,
)
from platform_core.quality.product_models import QualityDeviationPermitUse
from platform_core.quality.pure import remaining_quantity
from platform_core.quality.services.goods import permit_releases
from platform_core.quality.services.permits import needed_capacities
from platform_core.warehouse.pure import text6

from ..phase01.common import sid, utc

Row = dict[str, Any]


def _origin(obj: Any) -> Row:
    return {
        "created_by": sid(obj.created_by_id),
        "created_at": utc(obj.created_at),
        "row_version": obj.row_version,
    }


def _by[T](items: Iterable[T], field: str) -> dict[uuid.UUID, list[T]]:
    out: dict[uuid.UUID, list[T]] = defaultdict(list)
    for x in items:
        out[getattr(x, field)].append(x)
    return out


def _ids(values: Iterable[uuid.UUID]) -> list[str]:
    return [str(v) for v in values]


# ------------------------------------------------------------------------------------------- catalogues
def _approval(obj: QualityGrade | QualityDefect) -> Row:
    return {"approved_by": sid(obj.approved_by_id), "approved_at": utc(obj.approved_at)}


def grades(items: Sequence[QualityGrade]) -> list[Row]:
    return [
        {
            "grade_id": str(g.pk),
            "code": g.code,
            "name_fa": g.name_fa,
            "applies_to": g.applies_to,
            "rank": g.rank,
            "status": g.status,
            **_approval(g),
            **_origin(g),
        }
        for g in items
    ]


def defects(items: Sequence[QualityDefect]) -> list[Row]:
    return [
        {
            "defect_id": str(d.pk),
            "code": d.code,
            "name_fa": d.name_fa,
            "description_fa": d.description_fa,
            "applies_to": d.applies_to,
            "severity": d.severity,
            "status": d.status,
            **_approval(d),
            **_origin(d),
        }
        for d in items
    ]


# ------------------------------------------------------------------------------------------- standards
def specs(items: Sequence[QualitySpec]) -> list[Row]:
    now = db_now()
    in_force = dict(
        QualitySpecRevision.objects.filter(spec__in=items, status="APPROVED", effective_from__lte=now)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=now))
        .values_list("spec_id", "pk")
    )
    return [
        {
            "spec_id": str(s.pk),
            "code": s.code,
            "title_fa": s.title_fa,
            "subject": s.subject,
            "customer_id": sid(s.customer_id),
            "product_class_id": sid(s.product_class_id),
            "material_id": sid(s.material_id),
            "approved_revision_id": sid(in_force.get(s.pk)),
            **_origin(s),
        }
        for s in items
    ]


def _decision(r: QualitySpecRevision | QualitySamplePlanRevision) -> Row:
    return {
        "submitted_by": sid(r.submitted_by_id),
        "decided_by": sid(r.decided_by_id),
        "decided_at": utc(r.decided_at),
    }


def _characteristic(x: QualitySpecCharacteristic) -> Row:
    return {
        "characteristic_no": x.characteristic_no,
        "name_fa": x.name_fa,
        "method_fa": x.method_fa,
        "kind": x.kind,
        "target": text6(x.target),
        "lower": text6(x.lower),
        "upper": text6(x.upper),
        "uom": x.uom,
        "instrument_required": x.instrument_required,
    }


def spec_revisions(items: Sequence[QualitySpecRevision]) -> list[Row]:
    rows = QualitySpecCharacteristic.objects.filter(spec_revision__in=items).order_by("characteristic_no")
    characteristics = _by(rows, "spec_revision_id")
    criteria = _by(
        QualitySpecGradeCriterion.objects.filter(spec_revision__in=items)
        .select_related("characteristic")
        .order_by("criterion_no"),
        "spec_revision_id",
    )
    return [
        {
            "spec_revision_id": str(r.pk),
            "spec_id": str(r.spec_id),
            "revision_no": r.revision_no,
            "status": r.status,
            "sample_plan_revision_id": sid(r.sample_plan_revision_id),
            "characteristics": [_characteristic(x) for x in characteristics[r.pk]],
            "grade_criteria": [
                {
                    "grade_id": str(k.grade_id),
                    "characteristic_no": k.characteristic.characteristic_no if k.characteristic else None,
                    "criterion_fa": k.criterion_fa,
                }
                for k in criteria[r.pk]
            ],
            "change_reason": r.change_reason,
            "source_document_revision_id": sid(r.source_document_revision_id),
            "effective_from": utc(r.effective_from),
            "effective_to": utc(r.effective_to),
            **_decision(r),
            **_origin(r),
        }
        for r in items
    ]


# ------------------------------------------------------------------------------------------- sampling plans
def sample_plans(items: Sequence[QualitySamplePlan]) -> list[Row]:
    approved = dict(
        QualitySamplePlanRevision.objects.filter(sample_plan__in=items, status="APPROVED").values_list(
            "sample_plan_id", "pk"
        )
    )
    return [
        {
            "sample_plan_id": str(p.pk),
            "code": p.code,
            "title_fa": p.title_fa,
            "approved_revision_id": sid(approved.get(p.pk)),
            **_origin(p),
        }
        for p in items
    ]


def sample_plan_revisions(items: Sequence[QualitySamplePlanRevision]) -> list[Row]:
    rules = _by(
        QualitySamplePlanRule.objects.filter(sample_plan_revision__in=items).order_by("rule_no"),
        "sample_plan_revision_id",
    )
    return [
        {
            "sample_plan_revision_id": str(r.pk),
            "sample_plan_id": str(r.sample_plan_id),
            "revision_no": r.revision_no,
            "status": r.status,
            "method": r.method,
            "rules": [
                {
                    "rule_no": x.rule_no,
                    "quantity_from": x.quantity_from,
                    "quantity_to": x.quantity_to,
                    "sample_size": x.sample_size,
                    "severity": x.severity,
                    "accept_max": x.accept_max,
                    "reject_min": x.reject_min,
                }
                for x in rules[r.pk]
            ],
            "source_reference_fa": r.source_reference_fa,
            "change_reason": r.change_reason,
            **_decision(r),
            **_origin(r),
        }
        for r in items
    ]


# ------------------------------------------------------------------------------------------- defect reports
def defect_reports(items: Sequence[QualityDefectReport]) -> list[Row]:
    files = _by(
        QualityDefectReportEvidence.objects.filter(defect_report__in=items).order_by("added_at", "pk"),
        "defect_report_id",
    )
    return [
        {
            "defect_report_id": str(r.pk),
            "serial_id": sid(r.serial_id),
            "work_batch_id": None,  # PHASE_07
            "description_fa": r.description_fa,
            "evidence_document_revision_ids": _ids(f.document_revision_id for f in files[r.pk]),
            "status": r.status,
            "ncr_id": sid(r.ncr_id),
            "triage_note": r.triage_note,
            **_origin(r),
        }
        for r in items
    ]


# ------------------------------------------------------------------------------------------- NCR and CAPA
def _evidence(rows: Iterable[QualityNcrEvidence], stage: str) -> list[str]:
    return _ids(e.document_revision_id for e in rows if e.stage == stage)


def ncrs(items: Sequence[QualityNcr]) -> list[Row]:
    named = _by(QualityNcrDefect.objects.filter(ncr__in=items).order_by("defect_id"), "ncr_id")
    files = _by(QualityNcrEvidence.objects.filter(ncr__in=items).order_by("added_at", "pk"), "ncr_id")
    return [
        {
            "ncr_id": str(n.pk),
            "ncr_no": n.ncr_no,
            "state": n.state,
            "subject_kind": n.subject_kind,
            "material_lot_id": sid(n.material_lot_id),
            "serial_id": sid(n.serial_id),
            "work_batch_id": None,  # PHASE_07
            "qc_submission_id": None,  # PHASE_07
            "inspection_id": None,  # not built yet
            "required_grade_text": n.required_grade_text,
            "severity": n.severity,
            "defect_ids": _ids(d.defect_id for d in named[n.pk]),
            "title_fa": n.title_fa,
            "description_fa": n.description_fa,
            "affected_quantity_text": text6(n.affected_quantity),
            "affected_uom": n.affected_uom,
            "containment_note": n.containment_note,
            "contained_by": sid(n.contained_by_id),
            "contained_at": utc(n.contained_at),
            "root_cause_fa": n.root_cause_fa,
            "investigated_by": sid(n.investigated_by_id),
            "investigated_at": utc(n.investigated_at),
            "action_plan_approved_by": sid(n.action_plan_approved_by_id),
            "action_plan_approved_at": utc(n.action_plan_approved_at),
            "verification": {
                "result": "EFFECTIVE",
                "verified_by": sid(n.verified_by_id),
                "verified_at": utc(n.verified_at),
                "note": n.verification_note,
                "evidence_document_revision_ids": _evidence(files[n.pk], EvidenceStage.VERIFICATION),
            }
            if n.verified_at
            else None,
            "closure": {
                "closed_by": sid(n.closed_by_id),
                "closed_at": utc(n.closed_at),
                "note": n.closure_note,
                "evidence_document_revision_ids": _evidence(files[n.pk], EvidenceStage.CLOSURE),
            }
            if n.closed_at
            else None,
            **_origin(n),
        }
        for n in items
    ]


def capa_actions(items: Sequence[QualityCapaAction]) -> list[Row]:
    done = _by(
        QualityNcrEvidence.objects.filter(capa_action__in=items).order_by("added_at"), "capa_action_id"
    )
    checks = _by(
        QualityCapaCheck.objects.filter(capa_action__in=items).order_by("checked_at"), "capa_action_id"
    )
    proof = _by(
        QualityNcrEvidence.objects.filter(capa_check__capa_action__in=items).order_by("added_at"),
        "capa_check_id",
    )
    answers = dict(  # at most one live answer per action (unique constraint)
        QualityCapaAction.objects.filter(supersedes__in=items)
        .exclude(state=CapaState.CANCELLED)
        .values_list("supersedes_id", "pk")
    )
    return [
        {
            "capa_action_id": str(a.pk),
            "ncr_id": str(a.ncr_id),
            "action_no": a.action_no,
            "kind": a.kind,
            "state": a.state,
            "description_fa": a.description_fa,
            "owner_user_id": str(a.owner_id),
            "due_at": utc(a.due_at),
            "completed_by": sid(a.completed_by_id),
            "completed_at": utc(a.completed_at),
            "completion_evidence_document_revision_ids": _evidence(
                done[a.pk], EvidenceStage.ACTION_COMPLETION
            ),
            "effectiveness_checks": [
                {
                    "check_id": str(k.pk),
                    "result": k.result,
                    "checked_by": str(k.checked_by_id),
                    "checked_at": utc(k.checked_at),
                    "note": k.note,
                    "evidence_document_revision_ids": _evidence(proof[k.pk], EvidenceStage.EFFECTIVENESS),
                }
                for k in checks[a.pk]
            ],
            "supersedes_action_id": sid(a.supersedes_id),
            "superseded_by_action_id": sid(answers.get(a.pk)),
            "cancelled_by": sid(a.cancelled_by_id),
            "cancelled_at": utc(a.cancelled_at),
            "cancel_reason": a.cancel_reason,
            **_origin(a),
        }
        for a in items
    ]


# ------------------------------------------------------------------------------------------ deviation permits
def permits(items: Sequence[QualityDeviationPermit]) -> list[Row]:
    """Reserved: what the release records take from the permit; dispatched: what was booked at dispatch
    and not given back.
    ``missing_capacities``: DEC-019 Q6 for a lower grade, a proposal (N8-8) for other kinds."""
    given = _by(
        QualityDeviationPermitApproval.objects.filter(permit__in=items).order_by("approved_at"), "permit_id"
    )
    booked = _by(QualityDeviationPermitUse.objects.filter(permit__in=items), "permit_id")
    out = []
    for p in items:
        left = remaining_quantity(p.quantity, permit_releases(p.pk))
        gone = sum(u.quantity if u.entry_kind == "USE" else -u.quantity for u in booked[p.pk])
        waiting = p.state in (DeviationState.DRAFT, DeviationState.SUBMITTED)
        missing = needed_capacities(p.kind) - {a.capacity for a in given[p.pk]} if waiting else frozenset()
        out.append(
            {
                "deviation_permit_id": str(p.pk),
                "permit_no": p.permit_no,
                "kind": p.kind,
                "state": p.state,
                "serial_id": str(p.serial_id),
                "spec_revision_id": sid(p.spec_revision_id),
                "technical_package_id": sid(p.technical_package_id),
                "material_id": sid(p.material_id),
                "required_grade_id": sid(p.required_grade_id),
                "accepted_grade_id": sid(p.accepted_grade_id),
                "quantity": p.quantity,
                "reserved_quantity": p.quantity - left,
                "remaining_quantity": left,
                "dispatched_quantity": max(gone, 0),
                "unit": p.unit_id,
                "valid_from": utc(p.valid_from),
                "valid_to": utc(p.valid_to),
                "justification_fa": p.justification_fa,
                "customer_consent_document_revision_id": sid(p.customer_consent_document_revision_id),
                "approvals": [
                    {
                        "capacity": a.capacity,
                        "approved_by": str(a.approved_by_id),
                        "approved_at": utc(a.approved_at),
                        "note": a.note,
                    }
                    for a in given[p.pk]
                ],
                "missing_capacities": sorted(missing),
                **_origin(p),
            }
        )
    return out


def record_files(attached: Collection[uuid.UUID]) -> Callable[[Sequence[DocumentRevision]], list[Row]]:
    """Files of a case or a permit; ``attached`` = the ones that the record itself names."""

    def rows(revisions: Sequence[DocumentRevision]) -> list[Row]:
        return [
            {
                "document_revision_id": str(r.pk),
                "document_id": str(r.document_id),
                "title_fa": r.document.title_fa,
                "original_name": r.original_name,
                "size_bytes": r.size_bytes,
                "sha256": r.sha256,
                "uploaded_at": utc(r.uploaded_at),
                "attached": r.pk in attached,
                "scan_status": r.scan_status,
            }
            for r in revisions
        ]

    return rows
