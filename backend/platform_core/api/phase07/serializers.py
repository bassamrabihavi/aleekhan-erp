"""PHASE_07 read models (docs/api/planned/phase-07.yaml, 07.4). Every figure is counted by the functions of
0701 (``production/figures``); a page is serialised in one batch, never row by row.

What is not decided is never invented: ``standard_state`` is NOT_DECIDED and the earned minutes are null (no
SWU number, DEC-113)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models import Max, Sum

from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.production import figures as fig
from platform_core.production import models as m
from platform_core.production import ports
from platform_core.production.boards import CuttingRow, LineRow, OwnDay, PublicLine, WorkItem
from platform_core.production.calibration import Calibration, calibration_state
from platform_core.production.maintenance import CertificateState, certificates
from platform_core.production.material_facts import read as read_material
from platform_core.production.materials import uncounted
from platform_core.production.performance import READ as FIGURES_READ
from platform_core.production.performance import PersonRow, counts_for_people
from platform_core.production.policy import line_corrects_until
from platform_core.production.preview import parallel_operations, previews
from platform_core.production.refusals import R7
from platform_core.production.routereport import Named, RouteReport, route_warnings
from platform_core.production.shiftread import turn_of, turns_of
from platform_core.production.shifts import PlannedShift, next_shift, presence_list
from platform_core.production.standin import SupervisorChoice
from platform_core.production.startfor import Helper, StartNeeds
from platform_core.resources.models import LineInstance
from platform_core.warehouse.models import LotKind
from platform_core.warehouse.pure import text6

from ..phase01.common import sid, utc, utc_req

type Row = dict[str, Any]
ACTIVITY_READ: Final = "production.activity.read"
NOT_DECIDED: Final = {"standard_state": "NOT_DECIDED"}
NO_EARNED: Final = {"earned_standard_person_min": None, **NOT_DECIDED}


def text(value: Decimal | None) -> str:
    out = text6(value)
    assert out is not None
    return out


def ids(values: Iterable[uuid.UUID]) -> list[str]:
    return [str(v) for v in values]


def grouped[T](rows: Iterable[T], key: Callable[[T], uuid.UUID]) -> dict[uuid.UUID, list[T]]:
    out: dict[uuid.UUID, list[T]] = defaultdict(list)
    for r in rows:
        out[key(r)].append(r)
    return out


# =============================================================================================== orders
def work_orders(rows: Sequence[m.WorkOrder]) -> list[Row]:
    pks = [o.pk for o in rows]
    batched = dict(
        m.WorkBatch.objects.filter(work_order_id__in=pks, batch_kind="STANDARD")
        .exclude(status="CANCELLED")
        .values_list("work_order_id")
        .annotate(n=Sum("planned_qty"))
    )
    pairs = grouped(
        m.WorkOrderSeparatePair.objects.filter(work_order_id__in=pks).order_by("pk"),
        lambda p: p.work_order_id,
    )
    return [
        {
            "work_order_id": str(o.pk),
            "work_order_no": o.order_no,
            "serial_id": str(o.serial_id),
            "technical_package_id": sid(o.technical_package_id),
            "bom_revision_id": sid(o.bom_revision_id),
            "opc_revision_id": sid(o.opc_revision_id),
            "quantity": o.quantity,
            "uom": o.uom_id,
            "schedule_version_id": sid(o.schedule_version_id),
            "status": o.status,
            "batched_qty": batched.get(o.pk, 0),
            "warnings": [str(R7.PLAN_NOT_COMMITTED)] if o.released_at and not o.schedule_version_id else [],
            "released_by": sid(o.released_by_id),
            "released_at": utc(o.released_at),
            "confirmed_separate_pairs": [
                {
                    "first_operation_id": str(p.first_operation_id),
                    "second_operation_id": str(p.second_operation_id),
                    "confirmed_by": str(p.confirmed_by_id),
                    "confirmed_at": utc_req(p.confirmed_at),
                }
                for p in pairs[o.pk]
            ],
            "row_version": o.row_version,
        }
        for o in rows
    ]


def work_order(o: m.WorkOrder) -> Row:
    out = work_orders([o])[0]
    if uncounted(o.serial_id):
        out["warnings"].append(str(R7.MATERIAL_NOT_COUNTED))
    out["warnings"] += [str(w) for w in route_warnings(o)]
    return out


def _named(n: Named, key: str) -> Row:
    return {key: n.code, "operation_ids": ids(n.operation_ids), "bom_node_ids": ids(n.bom_node_ids)}


def route_check(r: RouteReport) -> Row:
    return {
        "work_order_id": str(r.work_order_id),
        "technical_package_id": sid(r.technical_package_id),
        "opc_revision_id": sid(r.opc_revision_id),
        "refusal": None if r.refusal is None else _named(r.refusal, "reason"),
        "warnings": [_named(w, "code") for w in r.warnings],
        "derived_units": [
            {"operation_id": str(o), "unit": str(unit), "units_per_output": n}
            for o, unit, n in r.derived_units
        ],
        "refused_choices": [
            {
                "executed_operation_ids": ids(c.executed),
                "skipped_operation_ids": ids(c.skipped),
                "reason": c.why.code,
                "operation_ids": ids(c.why.operation_ids),
            }
            for c in r.refused_choices
        ],
        "all_choices_tried": r.all_choices_tried,
        "separate_pairs_to_confirm": [
            {
                "kind": str(q.kind),
                "first_operation_id": str(q.first),
                "second_operation_id": str(q.second),
                "first_side_operation_ids": [str(x) for x in q.first_operations],
                "second_side_operation_ids": [str(x) for x in q.second_operations],
                "counted_as_one_unit": [
                    {"first_operation_id": str(a), "second_operation_id": str(b)} for a, b in q.one_unit
                ],
            }
            for q in r.questions
        ],
    }


def progress(order: m.WorkOrder, now: dt.datetime) -> Row:
    """Of the STANDARD batches; goods that came back stay outside the order."""
    live = m.WorkBatch.objects.filter(work_order=order, batch_kind="STANDARD").exclude(
        status__in=("MERGED", "CANCELLED")
    )
    pks = list(live.values_list("pk", flat=True))
    by_operation: dict[uuid.UUID, list[fig.OpFigures]] = defaultdict(list)
    for f in fig.operation_figures(pks).values():
        by_operation[f.opc_operation_id].append(f)
    labels = dict(
        m.BatchOperation.objects.filter(work_batch_id__in=pks).values_list(
            "opc_operation_id", "opc_operation__seq_label"
        )
    )
    attainable = sum(s.attainable for s in fig.batch_sums(pks).values())
    return {
        "work_order_id": str(order.pk),
        "quantity": order.quantity,
        "released_by_quality_qty": sum(f.out for fs in by_operation.values() for f in fs if f.is_final),
        "attainable_qty": attainable,
        "short_qty": order.quantity - attainable + fig.lost_after_receipt(order.pk),
        "operations": [
            {
                "opc_operation_id": str(o),
                "seq_label": labels[o],
                "units_per_output": fs[0].units_per_output,
                "required_qty": order.quantity * fs[0].units_per_output,
                "out_qty": sum(f.out for f in fs),
                "scrap_qty": sum(f.scrap for f in fs),
                "rework_open_qty": sum(f.rework for f in fs),
                "qc_undecided_qty": sum(f.undecided for f in fs),
                "qc_held_qty": sum(f.held for f in fs),
                "wip_ready_qty": sum(f.ready for f in fs),
            }
            for o, fs in by_operation.items()
        ],
        "as_of": utc_req(now),
    }


def genealogy(order_id: uuid.UUID) -> Row:
    """``complete``: every item of the BOM was counted in whole, from lots that can be traced, and no delivery
    waits for its count. A delivery that went back whole stays in the list and is marked: it is no material of
    the batch."""
    batches = m.WorkBatch.objects.filter(work_order_id=order_id).order_by("created_at", "pk")
    links = m.BatchLink.objects.filter(work_order_id=order_id).order_by("created_at", "pk")
    named = list(
        m.MaterialReceiptBatch.objects.filter(work_batch__work_order_id=order_id)
        .select_related("material_receipt__stock_ledger_entry__lot")
        .order_by("added_at", "pk")[:2001]
    )
    material = read_material([order_id])[order_id]
    back = {d.receipt_id for d in material.deliveries if material.went_back(d)}
    return {
        "work_order_id": str(order_id),
        "batch_ids": ids(batches.values_list("pk", flat=True)[:500]),
        "links": [
            {
                "link_id": str(x.pk),
                "kind": x.kind,
                "source_batch_id": str(x.source_batch_id),
                "target_batch_id": str(x.target_batch_id),
                "qty": x.qty,
                "line_split_request_id": sid(x.line_split_request_id),
                "created_at": utc_req(x.created_at),
            }
            for x in links[:1000]
        ],
        "materials": [
            {
                "material_receipt_id": str(x.material_receipt_id),
                "work_batch_id": str(x.work_batch_id),
                "stock_ledger_entry_id": str(x.material_receipt.stock_ledger_entry_id),
                "material_lot_id": str(x.material_receipt.stock_ledger_entry.lot_id),
                "lot_traceable": x.material_receipt.stock_ledger_entry.lot.lot_kind != LotKind.UNLOTTED,
                "went_back": x.material_receipt_id in back,
            }
            for x in named[:2000]
        ],
        "complete": len(named) <= 2000 and material.traced,
    }


# =============================================================================================== batches
def _hidden(caller: Caller, rows: Sequence[m.WorkBatch]) -> set[uuid.UUID]:
    """Batches whose quantity in the finished-goods store the caller must not learn now: he is counting there
    (``ports.hidden_goods``)."""
    released: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    received = m.FgReceiptMirror.objects.filter(work_batch_id__in=[b.pk for b in rows])
    for batch, release in received.values_list("work_batch_id", "qc_release_id"):
        released[batch].add(release)
    hide = ports.hidden_goods(
        caller,
        serial_ids={b.serial_id for b in rows},
        qc_release_ids={r for some in released.values() for r in some},
    )
    return {b.pk for b in rows if b.serial_id in hide.serial_ids or released[b.pk] & hide.qc_release_ids}


def work_batches(caller: Caller, rows: Sequence[m.WorkBatch]) -> list[Row]:
    """``fg_received_qty`` and ``receivable_qty`` (finished less received) are null, never 0, where they are
    hidden from the caller."""
    pks, hidden = [b.pk for b in rows], _hidden(caller, rows)
    operations, sums = fig.by_batch(fig.operation_figures(pks)), fig.batch_sums(pks)
    lines: dict[uuid.UUID, dict[uuid.UUID, None]] = defaultdict(dict)
    stands = m.BatchOperation.objects.filter(work_batch_id__in=pks, line__isnull=False)
    for batch, line in stands.order_by("route_position").values_list("work_batch_id", "line_id"):
        if line is not None:
            lines[batch][line] = None

    def one(b: m.WorkBatch) -> Row:
        ops, s = operations.get(b.pk, []), sums[b.pk]
        return {
            "work_batch_id": str(b.pk),
            "batch_kind": b.batch_kind,
            "source_kind": b.source_kind,
            "source_id": sid(b.source_id),
            "source_work_batch_id": sid(b.source_work_batch_id),
            "source_receipt_id": sid(b.source_receipt_id),
            "batch_no": b.batch_no,
            "work_order_id": str(b.work_order_id),
            "serial_id": str(b.serial_id),
            "serial_number": b.serial.serial_number,
            "opc_revision_id": str(b.opc_revision_id),
            "planned_qty": b.planned_qty,
            "uom": b.work_order.uom_id,
            "status": b.status,
            "line_ids": ids(lines[b.pk]),
            "complete_sets_qty": fig.complete_sets(ops)[0],
            "attainable_qty": s.attainable,
            "finished_qty": s.finished,
            "fg_received_qty": None if b.pk in hidden else s.received,
            "fg_settled_qty": s.settled,
            "receivable_qty": None if b.pk in hidden else s.receivable,
            "open_wip": fig.has_open_wip(b.status, ops),
            "row_version": b.row_version,
        }

    return [one(b) for b in rows]


def work_batch(caller: Caller, b: m.WorkBatch) -> Row:
    return work_batches(caller, [b])[0]


def batch_operations(caller: Caller, rows: Sequence[m.BatchOperation]) -> list[Row]:
    """``rows`` with ``opc_operation`` and ``work_batch__work_order__technical_package`` loaded."""
    batches = {o.work_batch_id for o in rows}
    figures = fig.operation_figures(batches)
    before = previews(caller, rows, figures)
    sections = m.BatchOperation.objects.filter(work_batch_id__in=batches, section_fork__isnull=False)
    beside = parallel_operations(list(sections.order_by("route_position")))

    def one(o: m.BatchOperation) -> Row:
        op, f = o.opc_operation, figures.get(o.pk)
        return {
            "batch_operation_id": str(o.pk),
            "work_batch_id": str(o.work_batch_id),
            "opc_operation_id": str(o.opc_operation_id),
            "seq_label": op.seq_label,
            "title_fa": op.title_fa,
            "op_kind": op.op_kind,
            "quality_gate": o.is_quality_gate,
            "is_final_gate": o.is_final_gate,
            "optional": op.optional,
            "alternative_group": op.alternative_group or None,
            "line_id": sid(o.line_id),
            "station_id": sid(o.station_id),
            "units_per_output": o.units_per_output,
            "state": o.state,
            "input_limit_qty": f.limit if f else 0,
            "intake_qty": f.intake if f else 0,
            "out_qty": f.out if f else 0,
            "scrap_qty": f.scrap if f else 0,
            "rework_open_qty": f.rework if f else 0,
            "wip_ready_qty": f.ready if f else 0,
            "withdrawn_qty": f.withdrawn if f else 0,
            "parallel_operation_ids": ids(beside.get(o.pk, [])),
            "replacement_qty": o.replacement_qty,
            "start_blockers": list(before[o.pk].blockers),
            "start_warnings": list(before[o.pk].warnings),
            **NOT_DECIDED,
            "row_version": o.row_version,
        }

    return [one(o) for o in rows]


OPERATIONS: Final = m.BatchOperation.objects.select_related(
    "opc_operation", "work_batch__work_order__technical_package", "work_batch__serial"
)


def batch_operation(caller: Caller, pk: uuid.UUID) -> Row:
    return batch_operations(caller, [OPERATIONS.get(pk=pk)])[0]


def line_splits(rows: Sequence[m.LineSplitRequest]) -> list[Row]:
    pks = [r.pk for r in rows]
    ops = grouped(
        m.LineSplitOperation.objects.filter(line_split_request_id__in=pks).order_by(
            "opc_operation__seq_label", "pk"
        ),
        lambda x: x.line_split_request_id,
    )
    shares = grouped(
        m.LineSplitShare.objects.filter(line_split_request_id__in=pks).order_by("pk"),
        lambda x: x.line_split_request_id,
    )
    return [
        {
            "line_split_request_id": str(r.pk),
            "work_order_id": str(r.work_order_id),
            "source_batch_id": sid(r.source_batch_id),
            "opc_operation_ids": [str(x.opc_operation_id) for x in ops[r.pk]],
            "shares": [{"line_id": str(x.line_id), "qty": x.qty} for x in shares[r.pk]],
            "reason": r.reason,
            "status": r.status,
            "requested_by": str(r.requested_by_id),
            "decided_by": sid(r.decided_by_id),
            "decided_at": utc(r.decided_at),
            "decision_reason": r.decision_reason or None,
            "row_version": r.row_version,
        }
        for r in rows
    ]


def bundles(rows: Sequence[m.Bundle]) -> list[Row]:
    labels = Counter(
        m.BundleLabel.objects.filter(bundle_id__in=[b.pk for b in rows]).values_list("bundle_id", flat=True)
    )
    return [
        {
            "bundle_id": str(b.pk),
            "work_batch_id": str(b.work_batch_id),
            "bundle_no": b.bundle_no,
            "qty": b.qty,
            "status": b.status,
            "label_revision": labels[b.pk],
            "row_version": b.row_version,
        }
        for b in rows
    ]


# =============================================================================================== floor
def activities(caller: Caller, rows: Sequence[m.ProductionActivity]) -> list[Row]:
    """The people of an activity are shown to who sees the line; who sees it as his own work sees himself."""
    pks = [a.pk for a in rows]
    of_line = P.scope_q(
        caller, ACTIVITY_READ, unit_field="batch_operation__line__org_unit_id", owner_fields=()
    )
    whole = set(m.ProductionActivity.objects.filter(of_line, pk__in=pks).values_list("pk", flat=True))
    people = grouped(
        m.ActivityParticipant.objects.filter(activity_id__in=pks)
        .select_related("member")
        .order_by("from_at", "pk"),
        lambda p: p.activity_id,
    )
    return [
        {
            "activity_id": str(a.pk),
            "batch_operation_id": str(a.batch_operation_id),
            "pass_kind": a.pass_kind,
            "rework_order_id": sid(a.rework_order_id),
            "state": a.state,
            "participants": [
                {"member_id": str(p.member_id), "from_at": utc_req(p.from_at), "to_at": utc(p.to_at)}
                for p in people[a.pk]
                if a.pk in whole or p.member.user_id == caller.user_id
            ],
            "station_id": sid(a.station_id),
            "machine_id": sid(a.machine_id),
            "started_at": utc_req(a.started_at),
            "closed_at": utc(a.closed_at),
            "overlap_flag": a.overlap_flag,
            "warnings": list(a.warnings),
            "row_version": a.row_version,
        }
        for a in rows
    ]


def ledger_entries(caller: Caller, rows: Sequence[m.QuantityLedgerEntry]) -> list[Row]:
    """Who recorded an entry is shown to himself and to who may see the figures of the people on its line
    (DEC-120 (c), REV-1027): output per person could be added up from it."""
    of_line = P.scope_q(
        caller, FIGURES_READ, unit_field="batch_operation__line__org_unit_id", owner_fields=()
    )
    pks = [e.pk for e in rows]
    known = set(m.QuantityLedgerEntry.objects.filter(of_line, pk__in=pks).values_list("pk", flat=True))
    ops = {e.batch_operation_id for e in rows}
    line = dict(m.BatchOperation.objects.filter(pk__in=ops).values_list("pk", "line_id"))
    turns = turns_of([(line[e.batch_operation_id], e.occurred_at) for e in rows], db_now())
    return [
        {
            "entry_id": str(e.pk),
            "transaction_id": str(e.transaction_id),
            "work_batch_id": str(e.work_batch_id),
            "batch_operation_id": str(e.batch_operation_id),
            "kind": e.kind,
            "pass_kind": e.pass_kind,
            "qty": e.qty,
            "uom": e.uom_id,
            "from_bucket": e.from_bucket,
            "to_bucket": e.to_bucket,
            "activity_id": sid(e.activity_id),
            "bundle_id": sid(e.bundle_id),
            "rework_order_id": sid(e.rework_order_id),
            "qc_submission_id": sid(e.qc_submission_id),
            "reason_code_id": sid(e.reason_code_id),
            "defect_code": e.defect_code,
            "reverses_entry_id": sid(e.reverses_entry_id),
            "occurred_at": utc_req(e.occurred_at),
            "recorded_at": utc_req(e.recorded_at),
            "outside_shift": e.outside_shift,
            "captured_offline": e.captured_offline,
            "recorded_by": str(e.recorded_by_id)
            if e.pk in known or e.recorded_by_id == caller.user_id
            else None,
            "corrected_by": turn.value,
        }
        for e, turn in zip(rows, turns, strict=True)
    ]


def posting_result(caller: Caller, entry: m.QuantityLedgerEntry) -> Row:
    rows = m.QuantityLedgerEntry.objects.filter(transaction_id=entry.transaction_id).order_by("entry_no")
    return {
        "transaction_id": str(entry.transaction_id),
        "entries": ledger_entries(caller, list(rows[:50])),
        "batch_operation": batch_operation(caller, entry.batch_operation_id),
    }


def qc_submissions(rows: Sequence[m.QcSubmission]) -> list[Row]:
    pks = [s.pk for s in rows]
    made = dict(
        m.QuantityLedgerEntry.objects.filter(
            qc_submission_id__in=pks, kind__in=("QC_SUBMIT", "REWORK_RETURN")
        ).values_list("qc_submission_id", "pk")
    )
    lines = grouped(
        m.QcDispositionEntry.objects.filter(qc_submission_id__in=pks)
        .select_related("ledger_entry")
        .order_by("ledger_entry__recorded_at", "disposition_id", "line_no"),
        lambda d: d.qc_submission_id,
    )
    back = {
        r.disposition_id: r
        for r in m.QcDispositionReversal.objects.filter(qc_submission_id__in=pks).select_related(
            "transaction"
        )
    }

    def one(s: m.QcSubmission) -> Row:
        mine = lines[s.pk]
        n = Counter[str]()
        for d in mine:
            if d.disposition_id not in back:
                n[d.outcome] += d.qty
                n[f"of {d.source}"] += d.qty
        decided = {d.disposition_id for d in mine}
        return {
            "qc_submission_id": str(s.pk),
            "work_batch_id": str(s.work_batch_id),
            "batch_operation_id": str(s.batch_operation_id),
            "is_final_gate": s.is_final_gate,
            "submission_no": s.submission_no,
            "origin": s.origin,
            "parent_submission_id": sid(s.parent_submission_id),
            "source_kind": s.source_kind,
            "source_id": sid(s.source_id),
            "submitted_qty": s.submitted_qty,
            "uom_code": s.uom_id,
            "ledger_entry_id": str(made[s.pk]),
            "undecided_qty": s.submitted_qty - n["of UNDECIDED"],
            "released_qty": n["RELEASED"],
            "rework_qty": n["REWORK"],
            "scrap_qty": n["SCRAP"],
            "held_qty": n["HOLD"] - n["of HELD"],
            "dispositions": [
                {
                    "disposition_id": str(d.disposition_id),
                    "outcome": d.outcome,
                    "source": d.source,
                    "qty": d.qty,
                    "defect_code": d.defect_code,
                    "applied_at": utc_req(d.ledger_entry.recorded_at),
                    "reversal_id": sid(r.reversal_id) if (r := back.get(d.disposition_id)) else None,
                    "reversed_at": utc_req(r.transaction.recorded_at) if r else None,
                }
                for d in mine[:200]
            ],
            "submitted_at": utc_req(s.submitted_at),
            "row_version": 1 + len(decided) + len(decided & set(back)),
        }

    return [one(s) for s in rows]


def rework_orders(rows: Sequence[m.ReworkOrder]) -> list[Row]:
    """``rows`` with ``batch_operation`` loaded."""
    plan = grouped(
        m.ReworkOperation.objects.filter(rework_order_id__in=[w.pk for w in rows]).order_by(
            "opc_operation__seq_label", "pk"
        ),
        lambda x: x.rework_order_id,
    )
    return [
        {
            "rework_order_id": str(w.pk),
            "work_batch_id": str(w.batch_operation.work_batch_id),
            "batch_operation_id": str(w.batch_operation_id),
            "origin": w.origin,
            "qc_submission_id": sid(w.qc_submission_id),
            "disposition_id": sid(w.disposition_id),
            "qty": w.qty,
            "returned_qty": w.returned_qty,
            "scrapped_qty": w.scrapped_qty,
            "work_operation_ids": [str(x.opc_operation_id) for x in plan[w.pk]],
            "state": w.state,
            "row_version": w.row_version,
        }
        for w in rows
    ]


# ================================================================================ approvals, transfers
def replacements(rows: Sequence[m.ReplacementRequest]) -> list[Row]:
    """``rows`` with ``batch_operation`` loaded."""
    pks = [r.pk for r in rows]
    scraps = grouped(
        m.ReplacementScrap.objects.filter(replacement_request_id__in=pks).order_by("pk"),
        lambda x: x.replacement_request_id,
    )
    extra = grouped(
        m.ReplacementAllowance.objects.filter(replacement_request_id__in=pks).order_by(
            "batch_operation__route_position"
        ),
        lambda x: x.replacement_request_id,
    )
    return [
        {
            "replacement_request_id": str(r.pk),
            "work_batch_id": str(r.batch_operation.work_batch_id),
            "scrapped_batch_operation_id": str(r.batch_operation_id),
            "scrap_entry_ids": [str(x.ledger_entry_id) for x in scraps[r.pk]],
            "qty": r.qty,
            "allowances": [
                {"batch_operation_id": str(x.batch_operation_id), "qty": x.qty} for x in extra[r.pk]
            ],
            "status": r.status,
            "needs_material": r.needs_material,
            "requested_by": str(r.requested_by_id),
            "decided_by": sid(r.decided_by_id),
            "decision_reason": r.decision_reason or None,
            "row_version": r.row_version,
        }
        for r in rows
    ]


def transfers(rows: Sequence[m.BatchTransfer]) -> list[Row]:
    """``rows`` with the batch, its serial and both lines loaded."""
    again = m.BatchTransfer.objects.filter(recount_of_id__in=[t.pk for t in rows])
    again = again.exclude(status__in=("DISPUTED", "WITHDRAWN"))
    recounted = dict(again.values_list("recount_of_id", "pk"))
    counted = [(t.pk, (t.to_line_id, t.decided_at)) for t in rows if t.status == "ACCEPTED" and t.decided_at]
    turns = turns_of([at for _, at in counted], db_now()) if counted else []
    turn = {pk: x.value for (pk, _), x in zip(counted, turns, strict=True)}
    return [
        {
            "batch_transfer_id": str(t.pk),
            "work_batch_id": str(t.work_batch_id),
            "batch_no": t.work_batch.batch_no,
            "serial_number": t.work_batch.serial.serial_number,
            "from_line_id": str(t.from_line_id),
            "from_line_title_fa": t.from_line.title_fa,
            "to_line_id": str(t.to_line_id),
            "to_line_title_fa": t.to_line.title_fa,
            "proposed_qty": t.proposed_qty,
            "received_qty": t.received_qty,
            "status": t.status,
            "proposed_by": str(t.proposed_by_id),
            "proposed_at": utc_req(t.created_at),
            "received_by": sid(t.received_by_id),
            "received_at": utc(t.decided_at),
            "sent_back_qty": t.sent_back_qty,
            "sent_back_by": sid(t.sent_back_by_id),
            "sent_back_at": utc(t.sent_back_at),
            "send_back_reason": t.send_back_reason or None,
            "recount_of": sid(t.recount_of_id),
            "recounted_by_transfer_id": sid(recounted.get(t.pk)),
            "corrected_by": turn.get(t.pk),
            "row_version": t.row_version,
        }
        for t in rows
    ]


# =============================================================================================== shifts
def shifts(rows: Sequence[m.ShiftInstance]) -> list[Row]:
    pks = [s.pk for s in rows]
    targets = grouped(
        m.ShiftTargetRevision.objects.filter(shift_instance_id__in=pks).order_by("-revision_no"),
        lambda t: t.shift_instance_id,
    )
    handed = dict(
        m.ShiftHandover.objects.filter(shift_instance_id__in=pks).values_list("shift_instance_id", "pk")
    )
    # DEC-118 (a): the supervisor of the next opened day receives, nobody else (REV-1054)
    receiver = {s.pk: following for s in rows
                if s.status == "HANDOVER_PENDING" and (following := next_shift(s))}  # fmt: skip
    now = db_now()
    return [
        {
            "shift_instance_id": str(s.pk),
            "line_id": str(s.line_id),
            "business_date": s.business_date.isoformat(),
            "calendar_revision_id": str(s.calendar_revision_id),
            "shift_id": str(s.shift_id),
            "planned_start_at": utc_req(s.planned_start_at),
            "planned_end_at": utc_req(s.planned_end_at),
            "status": s.status,
            "supervisor_user_id": str(s.supervisor_id),
            "opened_by": sid(s.created_by_id),
            "supervisor_replaced_at": utc(s.supervisor_replaced_at),
            "targets": [
                {
                    "revision_no": t.revision_no,
                    "target_person_min": text(t.target_person_min),
                    "source": t.source,
                    "reason": t.reason,
                    "created_by": sid(t.created_by_id),
                    "created_at": utc_req(t.created_at),
                }
                for t in reversed(targets[s.pk][:50])  # the latest ones, oldest first
            ],
            "handover_id": sid(handed.get(s.pk)),
            "receiver_user_id": sid(receiver[s.pk].supervisor_id if s.pk in receiver else None),
            "receiver_shift_instance_id": sid(receiver[s.pk].pk if s.pk in receiver else None),
            "corrected_by": turn_of(s, now).value,
            "line_corrects_until": utc_req(line_corrects_until(s.business_date, s.planned_end_at)),
            "row_version": s.row_version,
        }
        for s in rows
    ]


def named(u: User) -> Row:
    return {"user_id": str(u.pk), "display_name": u.display_name}


def supervisor_choice(c: SupervisorChoice) -> Row:
    """For the production manager alone; the reason of the last change may speak of a person."""
    s = c.shift
    return {
        "shift_instance_id": str(s.pk),
        "supervisor": named(c.supervisor),
        "replaced_user_id": sid(s.replaced_supervisor_id),
        "replaced_by": sid(s.supervisor_replaced_by_id),
        "replaced_at": utc(s.supervisor_replaced_at),
        "replace_reason": s.supervisor_replace_reason or None,
        "waiting_handovers": [
            {
                "handover_id": str(h.pk),
                "shift_instance_id": str(h.shift_instance_id),
                "business_date": h.shift_instance.business_date.isoformat(),
                "given_by": str(h.given_by_id),
                "submitted_at": utc_req(h.submitted_at),
            }
            for h in c.handovers[:50]
        ],
        "candidates": [
            {"user_id": str(p.user_id), "display_name": p.display_name, "name_mark": p.name_mark}
            for p in c.candidates[:200]
        ],
        "row_version": s.row_version,
    }


def shift_plan(line: LineInstance, day: dt.date, planned: list[PlannedShift] | None) -> Row:
    return {
        "line_id": str(line.pk),
        "business_date": day.isoformat(),
        "calendar_approved": planned is not None,
        "shifts": [
            {
                "shift_id": str(x.shift_id),
                "title_fa": x.title_fa,
                "planned_start_at": utc_req(x.start),
                "planned_end_at": utc_req(x.end),
                "shift_instance_id": sid(x.shift_instance_id),
            }
            for x in planned or []
        ],
    }


def presence(s: m.ShiftInstance) -> Row:
    rows = m.ShiftPresence.objects.filter(shift_instance=s).order_by("member__display_label", "member_id")
    last = rows.aggregate(at=Max("updated_at"))["at"]
    return {
        "shift_instance_id": str(s.pk),
        "entries": [{"member_id": str(p.member_id), "present": p.present} for p in rows],
        "recorded_at": utc_req(last),
        "row_version": s.row_version,
    }


def presence_board(s: m.ShiftInstance) -> Row:
    """For who records the presence: every person of the line, also the one nothing is recorded of."""
    return {
        "shift_instance_id": str(s.pk),
        "people": [
            {
                "member_id": str(p.pk),
                "display_label": p.display_label,
                "present": present,
                "name_mark": p.name_mark,  # type: ignore[attr-defined]
            }
            for p, present in presence_list(s)
        ],
        "recorded_at": utc(
            m.ShiftPresence.objects.filter(shift_instance=s).aggregate(at=Max("updated_at"))["at"]
        ),
        "row_version": s.row_version,
    }


def person_row(r: PersonRow) -> Row:
    """No SWU and no earned figure: the number is not given."""
    return {
        "member_id": str(r.member_id),
        "display_label": r.display_label,
        "opc_operation_id": str(r.opc_operation_id),
        "operation_title_fa": r.operation_title_fa,
        "good_qty": r.good,
        "scrap_qty": r.scrap,
        "rework_qty": r.rework,
        "group_work": r.group_work,
        "worked_person_min": text(r.worked_min),
        "rework_person_min": text(r.rework_min),
        "excluded_stop_min": text(r.excluded_min),
        "undecided_stop_min": text(r.undecided_min),
        **NO_EARNED,
    }


def helper(h: Helper) -> Row:
    return {
        "member_id": str(h.member_id),
        "display_label": h.display_label,
        "home_line_id": sid(h.home_line_id),
        "home_line_title_fa": h.home_line_title_fa,
        "busy": h.busy,
        "name_mark": h.name_mark,
    }


def start_needs(n: StartNeeds) -> Row:
    return {
        "batch_operation_id": str(n.batch_operation_id),
        "max_persons": n.max_persons,
        "machine_classes": [
            {"resource_class_id": str(c.pk), "label_fa": c.label_fa} for c in n.machine_classes
        ],
        "skill_needed": n.skill_needed,
        "people": [{"member_id": str(p), "skill_approved": able} for p, able in n.people],
    }


def handover(h: m.ShiftHandover) -> Row:
    lines = (
        m.ShiftHandoverLine.objects.filter(handover=h)
        .select_related("batch_operation__opc_operation", "batch_operation__work_batch__serial")
        .order_by("batch_operation__work_batch_id", "batch_operation__route_position")
    )
    return {
        "handover_id": str(h.pk),
        "shift_instance_id": str(h.shift_instance_id),
        "status": h.status,
        "wip_lines": [
            {
                "batch_operation_id": str(x.batch_operation_id),
                "batch_no": x.batch_operation.work_batch.batch_no,
                "serial_number": x.batch_operation.work_batch.serial.serial_number,
                "operation_title_fa": x.batch_operation.opc_operation.title_fa,
                "ready_qty": x.ready_qty,
                "rework_open_qty": x.rework_open_qty,
                "qc_undecided_qty": x.qc_undecided_qty,
                "counted_qty": x.counted_qty,
            }
            for x in lines[:1000]
        ],
        "open_downtime_ids": list(h.open_downtime_ids)[:200],
        "open_activity_ids": list(h.open_activity_ids)[:200],
        "open_offline_conflict_count": h.open_offline_conflict_count,
        "note": h.note,
        "given_by": str(h.given_by_id),
        "received_by": sid(h.received_by_id),
        "same_person": h.same_person,
        "submitted_at": utc_req(h.submitted_at),
        "decided_at": utc(h.decided_at),
        "row_version": h.row_version,
    }


def downtimes(rows: Sequence[m.ProductionDowntime]) -> list[Row]:
    return [
        {
            "production_downtime_id": str(d.pk),
            "line_id": str(d.line_id),
            "station_id": sid(d.station_id),
            "activity_id": sid(d.activity_id),
            "reason_code_id": str(d.reason_code_id),
            "machine_downtime_id": sid(d.machine_downtime_id),
            "started_at": utc_req(d.started_at),
            "ended_at": utc(d.ended_at),
            "status": d.status,
            "recorded_by": str(d.recorded_by_id),
            "recorded_at": utc_req(d.created_at),
            "recorded_late": bool(d.late_reason),
            "late_reason": d.late_reason or None,
            "counts_for_people": counts_for_people(d),
            "voided_by": None if d.voided_by is None else named(d.voided_by),
            "voided_at": utc(d.voided_at),
            "void_reason": d.void_reason or None,
            "row_version": d.row_version,
        }
        for d in rows
    ]


# =============================================================================================== lists
def reason_codes(rows: Sequence[m.ProductionReasonCode]) -> list[Row]:
    return [
        {
            "reason_code_id": str(r.pk),
            "kind": r.kind,
            "code": r.code,
            "title_fa": r.title_fa,
            "outside_operator_control": r.outside_operator_control,
            "needs_machine": r.needs_machine,
            "status": r.status,
            "proposed_by": sid(r.proposed_by_id),
            "decision_id": r.decision_id or None,
            "row_version": r.row_version,
        }
        for r in rows
    ]


def stations(rows: Sequence[m.ProductionStation]) -> list[Row]:
    work = grouped(
        m.StationOperation.objects.filter(station_id__in=[s.pk for s in rows]).order_by(
            "operation_template_id"
        ),
        lambda x: x.station_id,
    )
    return [
        {
            "station_id": str(s.pk),
            "line_id": str(s.line_id),
            "code": s.code,
            "title_fa": s.title_fa,
            "operation_template_ids": [str(x.operation_template_id) for x in work[s.pk]],
            "status": s.status,
            "row_version": s.row_version,
        }
        for s in rows
    ]


def devices(rows: Sequence[m.TerminalDevice]) -> list[Row]:
    return [
        {
            "device_id": str(d.pk),
            "device_no": d.device_no,
            "title_fa": d.title_fa,
            "line_id": sid(d.line_id),
            "status": d.status,
            "last_seen_at": utc(d.last_seen_at),
            "row_version": d.row_version,
        }
        for d in rows
    ]


def offline_conflicts(rows: Sequence[m.OfflineConflict]) -> list[Row]:
    """``rows`` with ``offline_event`` loaded."""
    return [
        {
            "offline_conflict_id": str(c.pk),
            "device_event_id": str(e.device_event_id),
            "device_id": str(e.device_id),
            "captured_by": str(e.captured_by_id),
            "kind": e.kind,
            "activity_id": str(e.activity_id),
            "qty": e.payload.get("qty"),
            "device_time": utc_req(e.device_time),
            "corrected_time": utc_req(e.corrected_time),
            "server_received_at": utc_req(e.received_at),
            "reason": e.reason,
            "status": c.status,
            "resolved_by": sid(c.resolved_by_id),
            "resolution_reason": c.resolution_reason,
            "row_version": c.row_version,
        }
        for c in rows
        for e in [c.offline_event]
    ]


# =============================================================================================== boards
def line_row(r: LineRow) -> Row:
    o = r.operation
    return {
        "line_id": str(r.line.pk),
        "line_code": r.line.code,
        "line_title_fa": r.line.title_fa,
        "shift_instance_id": sid(r.shift_instance_id),
        "work_batch_id": sid(o.work_batch_id if o else None),
        "batch_no": o.work_batch.batch_no if o else None,
        "serial_number": o.work_batch.serial.serial_number if o else None,
        "batch_operation_id": sid(o.pk if o else None),
        "opc_operation_id": sid(o.opc_operation_id if o else None),
        "operation_title_fa": o.opc_operation.title_fa if o else None,
        "wip_ready_qty": r.ready,
        "out_qty": r.out,
        **NO_EARNED,
        "open_downtime_count": r.open_downtimes,
    }


def public_line(r: PublicLine) -> Row:
    return {
        "line_code": r.code,
        "line_title_fa": r.title_fa,
        "state": r.state,
        "achievement_percent": None,
        "achievement_state": "NOT_DECIDED",
        "alert_codes": list(r.alerts),
    }


def cutting_row(r: CuttingRow) -> Row:
    return {
        "work_batch_id": str(r.batch.pk),
        "batch_no": r.batch.batch_no,
        "serial_id": str(r.batch.serial_id),
        "planned_qty": r.batch.planned_qty,
        "complete_sets_qty": r.complete_sets,
        "transferred_qty": r.transferred,
        "status": r.batch.status,
        "limiting_bom_node_id": sid(r.limiting_bom_node_id),
        "start_blockers": list(r.blockers),
        "start_warnings": list(r.warnings),
    }


def own_day(d: OwnDay) -> Row:
    line, s = d.line, d.shift
    return {
        "line": None
        if line is None
        else {"line_id": str(line.pk), "code": line.code, "title_fa": line.title_fa},
        "shift": None
        if s is None
        else {
            "shift_instance_id": str(s.pk),
            "business_date": s.business_date.isoformat(),
            "planned_start_at": utc_req(s.planned_start_at),
            "planned_end_at": utc_req(s.planned_end_at),
            "status": s.status,
            "corrected_by": d.corrected_by.value,
            "line_corrects_until": utc_req(line_corrects_until(s.business_date, s.planned_end_at)),
        },
        "recent_entries": [
            {
                "entry_id": str(x.entry.pk),
                "batch_operation_id": str(x.entry.batch_operation_id),
                "batch_operation_row_version": x.entry.batch_operation.row_version,
                "serial_number": x.entry.work_batch.serial.serial_number,
                "operation_title_fa": x.entry.batch_operation.opc_operation.title_fa,
                "kind": x.entry.kind,
                "qty": x.entry.qty,
                "occurred_at": utc_req(x.entry.occurred_at),
                "reversed": x.reversed,
            }
            for x in d.entries
        ],
        "recent_truncated": d.truncated,
    }


def work_item(w: WorkItem) -> Row:
    batch = w.operation.work_batch
    return {
        "batch_operation_id": str(w.operation.pk),
        "batch_no": batch.batch_no,
        "serial_number": batch.serial.serial_number,
        "operation_title_fa": w.operation.opc_operation.title_fa,
        "line_id": sid(w.operation.line_id),
        "done_qty": w.done,
        "remaining_qty": w.remaining,
        "running_activity_id": sid(w.running_activity_id),
        "start_blockers": list(w.blockers),
        "start_warnings": list(w.warnings),
    }


# =============================================================================================== maintenance
def maintenance_orders(rows: Sequence[m.MaintenanceOrder]) -> list[Row]:
    parts = grouped(
        m.SparePartNeed.objects.filter(maintenance_order_id__in=[o.pk for o in rows])
        .select_related("uom")
        .order_by("created_at", "pk"),
        lambda x: x.maintenance_order_id,
    )
    return [
        {
            "maintenance_order_id": str(o.pk),
            "order_no": o.order_no,
            "machine_id": str(o.machine_id),
            "kind": o.kind,
            "machine_downtime_id": sid(o.machine_downtime_id),
            "due_on": o.due_on.isoformat() if o.due_on else None,
            "description": o.description,
            "status": o.status,
            "spare_parts": [
                {
                    "spare_part_need_id": str(x.pk),
                    "material_id": sid(x.material_id),
                    "description": x.description,
                    "qty": text(x.qty),
                    "uom": x.uom.code,
                    "supply_reference": x.supply_reference,
                }
                for x in parts[o.pk][:100]
            ],
            "opened_by": str(o.opened_by_id),
            "opened_at": utc_req(o.created_at),
            "closed_at": utc(o.closed_at),
            # one column holds what was typed at the end; the state says which of the two it is
            "result_note": o.result_note if o.status == "DONE" else None,
            "cancellation_reason": o.result_note if o.status == "CANCELLED" else None,
            "row_version": o.row_version,
        }
        for o in rows
    ]


def _calibrations(pks: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[Calibration]]:
    out: dict[uuid.UUID, list[Calibration]] = defaultdict(list)
    for r in m.CalibrationRecord.objects.filter(instrument_id__in=list(pks)):
        out[r.instrument_id].append(Calibration(r.calibrated_on, r.result == "PASS", r.valid_until))
    return out


def _latest_certificates(pks: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Of the last calibration of each instrument: is its certificate there? With several on the last day the
    one without counts, so the warning is not hidden. No calibration at all: no entry."""
    last: dict[uuid.UUID, list[m.CalibrationRecord]] = {}
    for r in m.CalibrationRecord.objects.filter(instrument_id__in=pks).order_by("-calibrated_on"):
        same = last.setdefault(r.instrument_id, [])
        if not same or same[0].calibrated_on == r.calibrated_on:
            same.append(r)
    states = certificates(r for rows in last.values() for r in rows)
    order = list(CertificateState)
    return {i: str(min((states[r.pk].state for r in rows), key=order.index)) for i, rows in last.items()}


def in_calibration_state(
    rows: Iterable[m.MeasuringInstrument], state: str, today: dt.date
) -> list[uuid.UUID]:
    pks = [i.pk for i in rows]
    records = _calibrations(pks)
    return [pk for pk in pks if calibration_state(records[pk], today) == state]


def instruments(rows: Sequence[m.MeasuringInstrument], today: dt.date) -> list[Row]:
    records = _calibrations(i.pk for i in rows)
    papers = _latest_certificates([i.pk for i in rows])

    def one(i: m.MeasuringInstrument) -> Row:
        past = [r for r in records[i.pk] if r.calibrated_on <= today]
        latest = [r.valid_until for r in past if r.calibrated_on == max(x.calibrated_on for x in past)]
        valid = [v for v in latest if v is not None]
        until = min(valid) if valid and len(valid) == len(latest) else None
        return {
            "instrument_id": str(i.pk),
            "instrument_no": i.instrument_no,
            "title_fa": i.title_fa,
            "calibration_valid_until": until.isoformat() if until else None,
            "calibration_state": str(calibration_state(past, today)),
            "certificate_state": papers.get(i.pk),
            "status": i.status,
            "row_version": i.row_version,
        }

    return [one(i) for i in rows]


def calibrations(rows: Sequence[m.CalibrationRecord]) -> list[Row]:
    papers = certificates(rows)
    return [
        {
            "calibration_record_id": str(r.pk),
            "instrument_id": str(r.instrument_id),
            "calibrated_on": r.calibrated_on.isoformat(),
            "valid_until": r.valid_until.isoformat() if r.valid_until else None,
            "certificate_document_revision_id": sid(papers[r.pk].document_revision_id),
            "certificate_state": str(papers[r.pk].state),
            "result": r.result,
            "recorded_by": str(r.recorded_by_id),
        }
        for r in rows
    ]
