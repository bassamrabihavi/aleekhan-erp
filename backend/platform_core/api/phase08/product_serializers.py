"""PHASE_08 read models of inspections, decisions, releases and returns (``docs/api/planned/phase-08.yaml``,
step 08.4). As in :mod:`.serializers` a function renders a whole page and reads its rows once per page.

A product is counted (integer), a lot is measured (decimal text in its own unit): each has its own field and
the other one is ``null``."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from platform_core.production.models import QcSubmission, QuantityLedgerEntry
from platform_core.quality.lot_models import (
    QualityLotDefect,
    QualityLotEvidence,
    QualityLotInspection,
    QualityLotMeasurement,
)
from platform_core.quality.product_models import (
    QualityBlockedGoodsDisposition,
    QualityDeviationPermitUse,
    QualityDispositionLine,
    QualityDispositionReversal,
    QualityInspection,
    QualityInspectionDefect,
    QualityMeasurement,
    QualityProductEvidence,
    QualityProductHold,
    QualityReleaseRecord,
    QualityReturnDisposition,
    QualityReturnDispositionPart,
    QualityReturnNoticeRecord,
    QualityReturnReinspection,
)
from platform_core.quality.services import lots
from platform_core.quality.services.goods import Required
from platform_core.quality.services.product_reads import (
    Allowance,
    Decision,
    GradeSheet,
    ReleaseStatus,
    replaced_criticals_of,
    unit_of_serial,
)
from platform_core.warehouse.pure import text6

from ..phase01.common import sid, utc
from .serializers import Row, _by, _ids, _origin

AnyInspection = QualityInspection | QualityLotInspection


def _pieces(quantity: int, unit: str) -> Row:
    return {"quantity": quantity, "unit": unit}


# ------------------------------------------------------------------------------------------- inspections
def _of_product(i: QualityInspection, files: Sequence[QualityProductEvidence]) -> Row:
    return {
        "kind": i.kind,
        "material_lot_id": None,
        "qc_submission_id": sid(i.qc_submission_id),
        "return_reinspection_id": sid(i.return_reinspection_id),
        "serial_id": str(i.serial_id),
        "sample_plan_revision_id": sid(i.sample_plan_revision_id),
        "sample_size": i.sample_size,
        "inspected_quantity": i.inspected_quantity,
        "inspected_quantity_text": None,
        "lot_quantity_text": None,
        "uom": None,
        "written_result": None,
        "without_standard_reason": None,
        "lot_without_standard": None,
        "covered_hold_ids": None,
        "ncr_id": None,
        "decision_note": None,
        "required_grade": {
            "required_grade_text": i.required_grade_text,
            "grade_id": sid(i.required_grade_id),
            "mapping": i.required_grade_mapping,
            "order_version": i.required_order_version,
            "captured_at": utc(i.required_captured_at),
        },
        "evidence_document_revision_ids": _ids(f.document_revision_id for f in files),
        "incoming_disposition": None,
        "quality_hold_id": None,
    }


def _of_lot(i: QualityLotInspection, files: Sequence[QualityLotEvidence], marked: bool) -> Row:
    return {
        "kind": "INCOMING",
        "material_lot_id": str(i.material_lot_id),
        "qc_submission_id": None,
        "return_reinspection_id": None,
        "serial_id": None,
        "sample_plan_revision_id": None,
        "sample_size": None,
        "inspected_quantity": None,
        "inspected_quantity_text": text6(i.inspected_quantity),
        "lot_quantity_text": text6(i.lot_quantity),
        "uom": i.material_lot.uom_id,
        "written_result": i.written_result,
        "without_standard_reason": i.without_standard_reason,
        "lot_without_standard": marked,
        "covered_hold_ids": None if i.covered_holds is None else _ids(i.covered_holds),
        "ncr_id": sid(i.ncr_id),
        "decision_note": i.decision_note,
        "required_grade": None,
        "evidence_document_revision_ids": _ids(f.document_revision_id for f in files),
        "incoming_disposition": i.disposition,
        "quality_hold_id": sid(i.quality_hold_id),
    }


def inspections(items: Sequence[AnyInspection]) -> list[Row]:
    """Both kinds, mixed, in the order of ``items``."""
    of_products = [i for i in items if isinstance(i, QualityInspection)]
    of_lots = [i for i in items if isinstance(i, QualityLotInspection)]
    files = _by(
        QualityProductEvidence.objects.filter(inspection__in=of_products).order_by("added_at", "pk"),
        "inspection_id",
    )
    lot_files = _by(
        QualityLotEvidence.objects.filter(inspection__in=of_lots, lot_defect=None).order_by("added_at", "pk"),
        "inspection_id",
    )
    marked = lots.without_standard({i.material_lot_id for i in of_lots}) if of_lots else frozenset()
    replaced = replaced_criticals_of([i.pk for i in of_products], [i.pk for i in of_lots])
    out = []
    for i in items:
        if isinstance(i, QualityLotInspection):
            own = _of_lot(i, lot_files[i.pk], i.material_lot_id in marked)
        else:
            own = _of_product(i, files[i.pk])
        out.append(
            {
                "inspection_id": str(i.pk),
                "inspection_no": i.inspection_no,
                "status": i.status,
                "spec_revision_id": sid(i.spec_revision_id),
                "inspected_by": sid(i.inspected_by_id),
                "submitted_at": utc(i.submitted_at),
                "decided_by": sid(i.decided_by_id),
                "decided_at": utc(i.decided_at),
                "cancelled_by": sid(i.cancelled_by_id),
                "cancelled_at": utc(i.cancelled_at),
                "cancel_reason": i.cancel_reason,
                "note": i.note,
                "replaced_critical_defect_ids": _ids(replaced.get(i.pk, ())),
                **own,
                **_origin(i),
            }
        )
    return out


def measurements(items: Sequence[QualityMeasurement | QualityLotMeasurement]) -> list[Row]:
    """``items`` with ``characteristic`` loaded."""
    return [
        {
            "measurement_id": str(m.pk),
            "inspection_id": str(m.inspection_id),
            "characteristic_no": m.characteristic.characteristic_no,
            "sample_no": m.sample_no,
            "value": text6(m.value),
            "visual_result": m.visual_result,
            "uom": m.uom,
            "instrument_id": sid(m.instrument_id),
            "instrument_calibration": m.instrument_calibration,
            "judgement": m.judgement,
            "supersedes_measurement_id": sid(m.supersedes_id),
            "recorded_by": str(m.recorded_by_id),
            "recorded_at": utc(m.recorded_at),
        }
        for m in items
    ]


def defect_entries(items: Sequence[QualityInspectionDefect | QualityLotDefect]) -> list[Row]:
    """All of one kind: they belong to one inspection."""
    of_lot = bool(items) and isinstance(items[0], QualityLotDefect)
    rows: Any
    if of_lot:
        rows = QualityLotEvidence.objects.filter(lot_defect__in=items)
    else:
        rows = QualityProductEvidence.objects.filter(inspection_defect__in=items)
    files = _by(
        rows.order_by("added_at", "pk"),
        "lot_defect_id" if of_lot else "inspection_defect_id",
    )
    return [
        {
            "inspection_defect_id": str(d.pk),
            "inspection_id": str(d.inspection_id),
            "defect_id": str(d.defect_id),
            "severity": d.severity,
            "quantity": None if isinstance(d, QualityLotDefect) else d.quantity,
            "quantity_text": text6(d.quantity) if isinstance(d, QualityLotDefect) else None,
            "note": d.note,
            "evidence_document_revision_ids": _ids(f.document_revision_id for f in files[d.pk]),
            "supersedes_inspection_defect_id": sid(d.supersedes_id),
            "recorded_by": str(d.recorded_by_id),
            "recorded_at": utc(d.recorded_at),
        }
        for d in items
    ]


def grade_sheet(sheet: GradeSheet) -> Row:
    return {
        "inspection_id": str(sheet.inspection_id),
        "open_quantity": _pieces(sheet.open_quantity, sheet.unit),
        "lines": [
            {
                "grade_result_id": str(x.pk),
                "inspection_id": str(x.inspection_id),
                "grade_id": str(x.grade_id),
                "quantity": x.quantity,
                "unit": sheet.unit,
                "state": x.stage,
                "proposed_by": sid(sheet.proposed_by),
                "finalised_by": str(x.recorded_by_id) if x.stage == "FINAL" else None,
            }
            for x in sheet.lines
        ],
        "ungraded_quantity": sheet.ungraded_quantity,
        "row_version": sheet.row_version,
    }


# ------------------------------------------------------------------------------------------- decisions
def submissions(items: Sequence[QcSubmission], numbers: bool) -> list[Row]:
    """Read model of PHASE_07 with the figures of Quality: the lines of the decisions that stand. ``items``
    from ``product_reads.submissions``. undecided + released + rework + scrap + held = submitted.
    ``numbers``: ``product_reads.sees_numbers`` of the caller; without it both numbers are ``null``."""
    made = dict(
        QuantityLedgerEntry.objects.filter(
            qc_submission__in=items, kind__in=("QC_SUBMIT", "REWORK_RETURN")
        ).values_list("qc_submission_id", "pk")
    )
    done: dict[tuple[uuid.UUID, str], int] = {}
    taken_back = QualityDispositionReversal.objects.values("disposition_id")
    lines = QualityDispositionLine.objects.filter(disposition__qc_submission__in=items)
    for sub, kind, n in lines.exclude(disposition_id__in=taken_back).values_list(
        "disposition__qc_submission_id", "kind", "quantity"
    ):
        done[sub, kind] = done.get((sub, kind), 0) + n
    return [
        {
            "qc_submission_id": str(s.pk),
            "work_batch_id": str(s.work_batch_id),
            "batch_operation_id": str(s.batch_operation_id),
            "is_final_gate": s.is_final_gate,
            "batch_no": s.work_batch.batch_no if numbers else None,
            "serial_id": str(s.work_batch.serial_id),
            "serial_number": s.work_batch.serial.serial_number if numbers else None,
            "opc_revision_id": str(s.work_batch.opc_revision_id),
            "submission_no": s.submission_no,
            "origin": s.origin,
            "parent_submission_id": sid(s.parent_submission_id),
            "source_kind": s.source_kind,
            "source_id": sid(s.source_id),
            "submitted_quantity": _pieces(s.submitted_qty, str(s.uom_id)),
            "ledger_entry_id": str(made[s.pk]),
            "released_quantity": done.get((s.pk, "RELEASED"), 0),
            "rework_quantity": done.get((s.pk, "REWORK"), 0),
            "scrap_quantity": done.get((s.pk, "SCRAP"), 0),
            "held_quantity": s.held_now,  # type: ignore[attr-defined]
            "undecided_quantity": s.undecided_now,  # type: ignore[attr-defined]
            "submitted_at": utc(s.submitted_at),
        }
        for s in items
    ]


def disposition(found: Decision) -> Row:
    d, back = found.disposition, found.reversal
    return {
        "disposition_id": str(d.pk),
        "sequence_no": d.sequence_no,
        "inspection_id": str(d.inspection_id),
        "qc_submission_id": str(d.qc_submission_id),
        "decided_quantity": _pieces(sum(x.quantity for x in found.lines), str(d.qc_submission.uom_id)),
        "lines": [
            {
                "line_no": x.line_no,
                "kind": x.kind,
                "source": x.source,
                "quantity": x.quantity,
                "grade_id": sid(x.grade_id),
                "defect_id": sid(x.defect_id),
                "ncr_id": sid(x.ncr_id),
                "release_record_id": sid(found.records.get(x.pk)),
                "note": x.note,
            }
            for x in found.lines
        ],
        "decided_by": str(d.decided_by_id),
        "decided_at": utc(d.decided_at),
        "reversal": None
        if back is None
        else {
            "reversal_id": str(back.pk),
            "reason": back.reason,
            "reversed_by": str(back.reversed_by_id),
            "reversed_at": utc(back.reversed_at),
            "withdrawn_release_record_ids": _ids(found.withdrawn_record_ids),
        },
    }


# ------------------------------------------------------------------------------------------- release
def release_records(items: Sequence[QualityReleaseRecord]) -> list[Row]:
    parts = dict(
        QualityReturnDispositionPart.objects.filter(
            pk__in=[r.return_part_id for r in items if r.return_part_id]
        ).values_list("pk", "return_disposition_id")
    )
    return [
        {
            "release_record_id": str(r.pk),
            "state": r.state,
            "origin": r.origin,
            "work_batch_id": str(r.work_batch_id),
            "serial_id": str(r.serial_id),
            "inspection_id": str(r.inspection_id),
            "disposition_id": sid(r.disposition_id),
            "return_disposition_id": sid(parts.get(r.return_part_id)) if r.return_part_id else None,
            "replaces_record_id": sid(r.replaces_id),
            "customer_return_id": sid(r.customer_return_id),
            "grade_id": str(r.grade_id),
            "deviation_permit_id": sid(r.deviation_permit_id),
            "quantity": r.quantity,
            "closed_for_receipt_quantity": r.closed_for_receipt_quantity,
            "unit": str(r.unit_id),
            "released_by": str(r.released_by_id),
            "released_at": utc(r.released_at),
            "withdrawn_by": sid(r.withdrawn_by_id),
            "withdrawn_at": utc(r.withdrawn_at),
            "withdrawal_reason": r.withdrawal_reason,
            "row_version": r.row_version,
        }
        for r in items
    ]


def product_holds(items: Sequence[QualityProductHold]) -> list[Row]:
    return [
        {
            "product_hold_id": str(h.pk),
            "release_record_id": str(h.release_record_id),
            "status": h.status,
            "ncr_id": sid(h.ncr_id),
            "reason": h.reason,
            "applied_by": str(h.applied_by_id),
            "applied_at": utc(h.applied_at),
            "released_by": sid(h.released_by_id),
            "released_at": utc(h.released_at),
            "release_note": h.release_note,
            "row_version": h.row_version,
        }
        for h in items
    ]


def blocked_goods(items: Sequence[QualityBlockedGoodsDisposition]) -> list[Row]:
    return [
        {
            "blocked_goods_disposition_id": str(b.pk),
            "release_record_id": str(b.release_record_id),
            "product_hold_id": str(b.product_hold_id),
            "kind": b.kind,
            "quantity": b.quantity,
            "issued_quantity": b.issued_quantity,
            "state": b.state,
            "defect_id": sid(b.defect_id),
            "ncr_id": sid(b.ncr_id),
            "reason": b.reason,
            "decided_by": str(b.decided_by_id),
            "decided_at": utc(b.decided_at),
            "ended_by": sid(b.ended_by_id),
            "ended_at": utc(b.ended_at),
            "end_reason": b.end_reason,
            "row_version": b.row_version,
        }
        for b in items
    ]


def permit_uses(items: Sequence[QualityDeviationPermitUse]) -> list[Row]:
    """``items`` with ``return_reinspection`` loaded."""
    return [
        {
            "use_id": str(u.pk),
            "deviation_permit_id": str(u.permit_id),
            "kind": u.entry_kind,
            "release_record_id": str(u.release_record_id),
            "shipment_line_id": sid(u.shipment_line_id),
            "return_id": sid(u.return_reinspection.return_id) if u.return_reinspection else None,
            "quantity": u.quantity,
            "used_at": utc(u.booked_at),
        }
        for u in items
    ]


def _allowance(a: Allowance, unit: str) -> Row:
    return {
        "serial_id": str(a.serial_id),
        "grade_id": str(a.grade_id),
        "verdict": a.verdict,
        "active_released_quantity": a.active_released_quantity,
        "permit_remaining_quantity": a.permit_remaining_quantity,
        "allowed_quantity": a.allowed_quantity,
        "permit_ids": _ids(a.permit_ids),
        "refusal": a.refusal,
        "unit": unit,
        "computed_at": utc(a.computed_at),
    }


def allowance(a: Allowance) -> Row:
    return _allowance(a, unit_of_serial(a.serial_id))


def _required(r: Required, at: Any) -> Row:
    return {
        "required_grade_text": r.text,
        "grade_id": sid(r.grade.pk) if r.grade else None,
        "mapping": r.mapping,
        "order_version": r.order_version,
        "captured_at": utc(at),
    }


def release_status(s: ReleaseStatus) -> Row:
    unit = unit_of_serial(s.serial_id)
    return {
        "serial_id": str(s.serial_id),
        "required_grade": _required(s.required, s.computed_at),
        "unit": unit,
        "active_quantity": s.active_quantity,
        "on_hold_quantity": s.on_hold_quantity,
        "submission_held_quantity": s.submission_held_quantity,
        "grades": [_allowance(a, unit) for a in s.grades],
        "computed_at": utc(s.computed_at),
    }


# ------------------------------------------------------------------------------------------- returned goods
def return_dispositions(items: Sequence[QualityReturnDisposition]) -> list[Row]:
    rows = QualityReturnDispositionPart.objects.filter(return_disposition__in=items).order_by("part_no")
    parts = _by(rows, "return_disposition_id")
    made = dict(
        QualityReleaseRecord.objects.filter(return_part__in=[p.pk for ps in parts.values() for p in ps])
        .exclude(origin="CORRECTION")
        .values_list("return_part_id", "pk")
    )
    return [
        {
            "return_disposition_id": str(d.pk),
            "inspection_id": str(d.inspection_id),
            "ncr_id": sid(d.ncr_id),
            "parts": [
                {
                    "part_no": p.part_no,
                    "outcome": p.outcome,
                    "quantity": p.quantity,
                    "original_release_record_id": str(p.original_release_record_id),
                    "grade_id": sid(p.grade_id),
                    "defect_id": sid(p.defect_id),
                    "note": p.note,
                    "release_record_id": sid(made.get(p.pk)),
                }
                for p in parts[d.pk]
            ],
            "decided_by": str(d.decided_by_id),
            "decided_at": utc(d.decided_at),
        }
        for d in items
    ]


def _shipped(value: Mapping[str, int] | None) -> list[Row] | None:
    if value is None:
        return None
    return [{"release_record_id": pk, "quantity": n} for pk, n in sorted(value.items())]


def return_reinspections(items: Sequence[QualityReturnReinspection]) -> list[Row]:
    named = _by(
        QualityReturnNoticeRecord.objects.filter(notice_id__in=[q.notice_id for q in items]).order_by(
            "release_record_id"
        ),
        "notice_id",
    )
    live = dict(
        QualityInspection.objects.filter(return_reinspection__in=items)
        .exclude(status="CANCELLED")
        .values_list("return_reinspection_id", "pk")
    )
    decided = list(QualityReturnDisposition.objects.filter(return_reinspection__in=items))
    answers = dict(
        zip((d.return_reinspection_id for d in decided), return_dispositions(decided), strict=True)
    )
    return [
        {
            "return_reinspection_id": str(q.pk),
            "return_id": str(q.return_id),
            "state": q.state,
            "shipment_line_id": sid(q.shipment_line_id),
            "receipt_id": sid(q.receipt_id),
            "graded_release_record_id": sid(q.graded_release_record_id),
            "serial_id": str(q.serial_id),
            "original_release_record_ids": _ids(n.release_record_id for n in named[q.notice_id]),
            "counted_quantity": _pieces(q.counted_quantity, str(q.unit_id)),
            "shipped_quantities": _shipped(q.shipped_quantities),
            "origin": q.origin,
            "reason": q.reason,
            "received_at": utc(q.received_at),
            "inspection_id": sid(live.get(q.pk)),
            "disposition": answers.get(q.pk),
            **_origin(q),
        }
        for q in items
    ]
