"""PHASE_06 read models (contract 0.17.0-draft, 06.4): the 06.3 engine rows as the OpenAPI schemas name them.

* Every figure comes from a stored row or an engine computation; an unknown value is ``null`` (never 0).
  Quantities are decimal TEXT (``pure.text6``), never a JSON number; the direction of a movement is its kind.
* Lists are serialised per page in one batch (related rows read once per page, never per row).
* No price / cost / tax / value field exists anywhere (Gate; DEC-103 (a)); an ``IGNORED_SENSITIVE`` column is
  never stored, so nothing here can carry it.
* ``available_qty`` of a lot is the DEC-015 (a) figure (RELEASED on hand - reserved, else 0) only while the
  DEC-015 gate is open (APPROVED (a)); with the gate closed it is ``null``.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models import Count, Q

from platform_core.integration.models import ImportBatch, RowStatus, StagingRow
from platform_core.integration.phase06_models import (
    ErpReconciliation,
    FindingStatus,
    ImportProfile,
    ImportProfileRevision,
    ReconciliationFinding,
)
from platform_core.supply.material_models import (
    EtaRevision,
    RequirementRow,
    RequirementRun,
    SupplyOrderLine,
)
from platform_core.warehouse import gates, ports
from platform_core.warehouse.models import (
    CycleCount,
    CycleCountLine,
    GapCase,
    GapReceiptAllocation,
    GapState,
    LotBalance,
    LotQualityStatus,
    MaterialLot,
    MaterialReceipt,
    MaterialReservation,
    QualityHold,
    ReservationState,
    Separation,
    SeparationLine,
    SourceSnapshot,
    SourceSnapshotLine,
    StockLedgerEntry,
    WarehouseLocation,
)
from platform_core.warehouse.pure import ZERO, freshness
from platform_core.warehouse.pure import text6 as _t
from platform_core.warehouse.snapshots import snapshot_flags, threshold_of

from ..phase01.common import sid, utc, utc_req

GAP_OPEN: Final = (GapState.OPEN, GapState.REFERRED_TO_SUPPLY, GapState.SUPPLY_ANNOUNCED)
COUNTED_ACTIVE: Final = (
    ReservationState.RESERVED,
    ReservationState.PARTIALLY_ISSUED,
    ReservationState.ISSUED,
)
CELL_REFS_MAX: Final = 50


def q(value: Decimal | None) -> str | None:
    return _t(value)


def q0(value: Decimal | None) -> str:
    out = _t(value if value is not None else ZERO)
    assert out is not None
    return out


def none_if_blank(value: str | None) -> str | None:
    return value or None


def rows_of[T](one: Callable[[T], dict[str, Any]]) -> Callable[[Sequence[T]], list[dict[str, Any]]]:
    def many(items: Sequence[T]) -> list[dict[str, Any]]:
        return [one(x) for x in items]

    return many


def iso_z(text: str | None) -> str | None:
    """Engine ISO text (``+00:00``) -> the contract's UTC ``Z`` form."""
    if text is None:
        return None
    return utc(dt.datetime.fromisoformat(text))


# ======================================================================================== import / profiles
def import_profile_revision(r: ImportProfileRevision) -> dict[str, Any]:
    return {
        "import_profile_revision_id": str(r.pk),
        "import_profile_id": str(r.profile_id),
        "revision_no": r.revision_no,
        "sheet_name": r.sheet_name,
        "header_row": r.header_row,
        "header_mappings": list(r.header_mappings),
        "unit_declarations": list(r.unit_declarations),
        "status": r.status,
        "change_reason": r.change_reason,
        "proposed_by": sid(r.proposed_by_id),
        "decided_by": sid(r.decided_by_id),
        "decided_at": utc(r.decided_at),
        "row_version": r.row_version,
    }


def import_profile(p: ImportProfile, *, with_revisions: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "import_profile_id": str(p.pk),
        "code": p.code,
        "name_fa": p.name_fa,
        "source_code": p.source.code,
        "target": p.target,
        "status": p.status,
        "current_revision_id": sid(p.current_revision_id),
        "row_version": p.row_version,
    }
    if with_revisions:
        revs = ImportProfileRevision.objects.filter(profile=p).order_by("-revision_no")[:50]
        out["revisions"] = [import_profile_revision(r) for r in revs]
    return out


def import_batches(items: Sequence[ImportBatch]) -> list[dict[str, Any]]:
    ids = [b.pk for b in items]
    snaps = {
        s.import_batch_id: s
        for s in SourceSnapshot.objects.filter(import_batch_id__in=ids).only(
            "id", "import_batch_id", "control_totals"
        )
    }
    kinds: dict[Any, set[str]] = defaultdict(set)
    for bid, codes in StagingRow.objects.filter(
        batch_id__in=ids, validation_status=RowStatus.ERROR
    ).values_list("batch_id", "error_codes"):
        kinds[bid].update(str(c) for c in codes or [])
    out = []
    for b in items:
        s = snaps.get(b.pk)
        out.append(
            {
                "import_batch_id": str(b.pk),
                "source_code": b.source.code,
                "source_snapshot_id": sid(s.pk) if s is not None else None,
                "file_sha256": b.file_sha256,
                "byte_size": b.byte_size,
                "original_name": b.original_name,
                "status": b.status,
                "source_as_of": utc(b.source_as_of),
                "received_at": utc_req(b.received_at),
                "row_count": b.row_count,
                "error_row_count": b.error_row_count,
                "finding_count": len(kinds.get(b.pk, ())),
                "control_totals": list(s.control_totals) if s is not None else [],
                "row_version": b.row_version,
            }
        )
    return out


def import_batch(b: ImportBatch) -> dict[str, Any]:
    return import_batches([b])[0]


def import_findings(batch: ImportBatch) -> list[dict[str, Any]]:
    """Value-free validation findings of a batch: per row error code, the rows and their cell refs."""
    by_code: dict[str, list[str]] = defaultdict(list)
    rows = StagingRow.objects.filter(batch=batch, validation_status=RowStatus.ERROR).order_by("row_number")
    for row in rows.values("row_number", "payload", "error_codes")[:10_000]:
        ref = _row_ref(row["payload"], row["row_number"])
        for c in row["error_codes"] or []:
            by_code[str(c)].append(ref)
    return [
        {
            "kind": code,
            "severity": "ERROR",
            "row_count": len(refs),
            "cell_refs": refs[:CELL_REFS_MAX],
            "cell_refs_truncated": len(refs) > CELL_REFS_MAX,
        }
        for code, refs in sorted(by_code.items())
    ]


def _row_ref(payload: Mapping[str, Any], row_number: int) -> str:
    item = payload.get("item_code") if isinstance(payload, Mapping) else None
    ref = item.get("ref") if isinstance(item, Mapping) else None
    return str(ref)[:40] if ref else f"row {row_number}"


def staging_row(r: StagingRow) -> dict[str, Any]:
    payload = r.payload if isinstance(r.payload, Mapping) else {}
    mapped: dict[str, str | None] = {}
    for field, cell in sorted(payload.items()):
        if field == "uom_code" or not isinstance(cell, Mapping):
            continue
        v = cell.get("v")
        mapped[str(field)[:64]] = None if v is None else str(v)[:500]
    return {
        "row_no": r.row_number,
        "source_cell_ref": _row_ref(payload, r.row_number),
        "status": r.validation_status,
        "error_codes": [str(c)[:64] for c in (r.error_codes or [])][:20],
        "mapped": dict(list(mapped.items())[:20]),
        "uom": payload.get("uom_code"),
    }


# =========================================================================================== snapshots
def banner(raw: Mapping[str, Any]) -> dict[str, Any]:
    return {**raw, "as_of": iso_z(raw.get("as_of"))}


def source_snapshot(s: SourceSnapshot, *, now: dt.datetime) -> dict[str, Any]:
    threshold, _basis = threshold_of(s.source.code)
    return {
        "source_snapshot_id": str(s.pk),
        "import_batch_id": str(s.import_batch_id),
        "source_code": s.source.code,
        "file_sha256": s.import_batch.file_sha256,
        "as_of": utc(s.as_of),
        "status": s.status,
        "freshness": str(freshness(s.as_of, threshold, now)),
        "flags": snapshot_flags(s),
        "line_count": s.line_count,
        "unmatched_line_count": s.unmatched_line_count,
        "balance_mismatch_count": s.balance_mismatch_count,
        "control_totals": list(s.control_totals),
        "accounted_by": sid(s.accounted_by_id),
        "accounted_at": utc(s.accounted_at),
        "superseded_by_id": sid(s.superseded_by_id),
        "row_version": s.row_version,
    }


def snapshot_line(ln: SourceSnapshotLine) -> dict[str, Any]:
    return {
        "line_id": str(ln.pk),
        "source_cell_ref": ln.source_cell_ref,
        "material_id": sid(ln.material_id),
        "item_code_text": ln.item_code_text,
        "uom_label": ln.uom_label,
        "uom": ln.uom_id,
        "store_code_text": none_if_blank(ln.store_code_text),
        "opening_qty": q(ln.opening_qty),
        "inbound_qty": q(ln.inbound_qty),
        "outbound_qty": q(ln.outbound_qty),
        "closing_qty": q(ln.closing_qty),
        "balance_check": ln.balance_check,
        "match_status": ln.match_status,
    }


# =========================================================================================== reconciliation
def reconciliations(items: Sequence[ErpReconciliation]) -> list[dict[str, Any]]:
    ids = [r.pk for r in items]
    counts = {
        row["reconciliation_id"]: row
        for row in ReconciliationFinding.objects.filter(reconciliation_id__in=ids)
        .values("reconciliation_id")
        .annotate(n=Count("id"), open=Count("id", filter=Q(status=FindingStatus.OPEN)))
        .order_by()
    }
    out = []
    for r in items:
        c = counts.get(r.pk, {"n": 0, "open": 0})
        out.append(
            {
                "reconciliation_id": str(r.pk),
                "source_snapshot_id": str(r.source_snapshot_id),
                "snapshot_as_of": utc(r.source_snapshot.as_of),
                "operational_as_of": utc_req(r.operational_as_of),
                "status": r.status,
                "open_finding_count": c["open"],
                "finding_count": c["n"],
                "control_totals": list(r.control_totals),
                "created_by": sid(r.created_by_id),
                "signed_off_by": sid(r.signed_off_by_id),
                "signed_off_at": utc(r.signed_off_at),
                "row_version": r.row_version,
            }
        )
    return out


def reconciliation(r: ErpReconciliation) -> dict[str, Any]:
    return reconciliations([r])[0]


def finding(f: ReconciliationFinding) -> dict[str, Any]:
    return {
        "reconciliation_finding_id": str(f.pk),
        "reconciliation_id": str(f.reconciliation_id),
        "material_id": sid(f.material_id),
        "entity_reference": f.entity_reference,
        "erp_value": q(f.erp_value),
        "operational_value": q(f.operational_value),
        "uom": f.uom_id,
        "difference": q(f.difference),
        "status": f.status,
        "resolution_type": f.resolution_type,
        "evidence_document_id": sid(f.evidence_document_id),
        "task_id": sid(f.task_id),
        "decided_by": sid(f.decided_by_id),
        "decided_at": utc(f.decided_at),
        "note": none_if_blank(f.note),
        "row_version": f.row_version,
    }


# =========================================================================================== stock
def location(x: WarehouseLocation) -> dict[str, Any]:
    return {
        "warehouse_location_id": str(x.pk),
        "code": x.code,
        "name_fa": x.name_fa,
        "kind": x.kind,
        "parent_id": sid(x.parent_id),
        "is_quarantine_area": x.is_quarantine_area,
        "status": x.status,
        "row_version": x.row_version,
    }


def lots(items: Sequence[MaterialLot]) -> list[dict[str, Any]]:
    ids = [lt.pk for lt in items]
    balances: dict[Any, list[LotBalance]] = defaultdict(list)
    for b in LotBalance.objects.filter(lot_id__in=ids).order_by("location_id"):
        balances[b.lot_id].append(b)
    stock_open = gates.is_open("DEC-015")
    quality = ports.inspection()  # DEC-156: the mark belongs to the lot, whoever reads it (REV-1402)
    marked = quality.without_standard(ids) if quality is not None and ids else frozenset()
    out = []
    for lt in items:
        rows = [b for b in balances.get(lt.pk, []) if b.on_hand_qty or b.reserved_qty]
        on_hand = sum((b.on_hand_qty for b in rows), ZERO)
        reserved = sum((b.reserved_qty for b in rows), ZERO)
        free = on_hand - reserved if lt.quality_status == LotQualityStatus.RELEASED else ZERO
        out.append(
            {
                "material_lot_id": str(lt.pk),
                "material_id": str(lt.material_id),
                "lot_no": lt.lot_no,
                "lot_kind": lt.lot_kind,
                "parent_lot_id": sid(lt.parent_lot_id),
                "uom": lt.uom_id,
                "quality_status": lt.quality_status,
                "without_standard": None if quality is None else lt.pk in marked,
                "grade_text": lt.grade_text,
                "expiry_date": lt.expiry_date.isoformat() if lt.expiry_date else None,
                "owner_kind": lt.owner_kind,
                "owner_customer_id": sid(lt.owner_customer_id),
                "nominal_qty": q(lt.nominal_qty),
                "usable_qty": q(lt.usable_qty),
                "on_hand_qty": q0(on_hand),
                "reserved_qty": q0(reserved),
                "available_qty": q0(max(free, ZERO)) if stock_open else None,
                "balances": [
                    {
                        "location_id": str(b.location_id),
                        "on_hand_qty": q0(b.on_hand_qty),
                        "reserved_qty": q0(b.reserved_qty),
                    }
                    for b in rows[:50]
                ],
                "receipt_id": sid(lt.receipt_id),
                "physical_tag": lt.physical_tag,
                "row_version": lt.row_version,
            }
        )
    return out


def lot(lt: MaterialLot) -> dict[str, Any]:
    return lots([lt])[0]


def entry(e: StockLedgerEntry) -> dict[str, Any]:
    return {
        "entry_id": str(e.pk),
        "transaction_id": str(e.transaction_id),
        "kind": e.kind,
        "material_id": str(e.material_id),
        "material_lot_id": str(e.lot_id),
        "qty": q0(e.qty),
        "uom": e.uom_id,
        "from_location_id": sid(e.from_location_id),
        "to_location_id": sid(e.to_location_id),
        "serial_id": sid(e.serial_id),
        "separation_id": sid(e.separation_id),
        "reservation_id": sid(e.reservation_id),
        "receipt_id": sid(e.receipt_id),
        "cycle_count_id": sid(e.cycle_count_id),
        "source_snapshot_id": sid(e.source_snapshot_id),
        "external_ref": e.external_ref,
        "reverses_entry_id": sid(e.reverses_entry_id),
        "reason": none_if_blank(e.reason),
        "occurred_at": utc_req(e.occurred_at),
        "recorded_by": sid(e.recorded_by_id),
    }


def posting(
    transaction_id: uuid.UUID, entries: Sequence[StockLedgerEntry], lot_rows: Sequence[MaterialLot]
) -> dict[str, Any]:
    fresh = list(MaterialLot.objects.filter(pk__in=[lt.pk for lt in lot_rows]).order_by("lot_no", "id"))
    # the first 200 of each (contract maxItems); the counts say how many the transaction holds (an unlotted
    # opening posts one entry per material, DEC-095 (c)) - the ledger list shows the rest
    return {
        "transaction_id": str(transaction_id),
        "entry_count": len(entries),
        "lot_count": len(fresh),
        "entries": [entry(e) for e in entries[:200]],
        "lots": lots(fresh[:200]),
    }


def gap_allocation(a: GapReceiptAllocation) -> dict[str, Any]:
    return {"gap_case_id": str(a.gap_case_id), "receipt_id": str(a.receipt_id), "qty": q0(a.qty)}


def receipts(items: Sequence[MaterialReceipt]) -> list[dict[str, Any]]:
    ids = [r.pk for r in items]
    lot_rows: dict[Any, list[MaterialLot]] = defaultdict(list)
    for lt in MaterialLot.objects.filter(receipt_id__in=ids).order_by("lot_no", "id"):
        lot_rows[lt.receipt_id].append(lt)
    allocs: dict[Any, list[GapReceiptAllocation]] = defaultdict(list)
    for a in GapReceiptAllocation.objects.filter(receipt_id__in=ids).order_by("allocated_at", "id"):
        allocs[a.receipt_id].append(a)
    return [
        {
            "receipt_id": str(r.pk),
            "receipt_no": r.receipt_no,
            "supply_order_id": sid(r.supply_order_id),
            "external_ref": r.external_ref,
            "received_at": utc_req(r.received_at),
            "posted_by": sid(r.posted_by_id),
            "lots": lots(lot_rows.get(r.pk, [])[:100]),
            "gap_allocations": [gap_allocation(a) for a in allocs.get(r.pk, [])[:100]],
        }
        for r in items
    ]


def receipt(r: MaterialReceipt) -> dict[str, Any]:
    return receipts([r])[0]


def count_line(ln: CycleCountLine, *, show_expected: bool) -> dict[str, Any]:
    return {
        "count_line_id": str(ln.pk),
        "material_id": str(ln.material_id),
        "material_lot_id": sid(ln.lot_id),
        "location_id": str(ln.location_id),
        "counted_qty": q0(ln.counted_qty),
        "uom": ln.uom_id,
        "expected_qty": q(ln.expected_qty) if show_expected else None,
        "variance_qty": q(ln.variance_qty) if show_expected else None,
        "counted_by": sid(ln.counted_by_id),
        "counted_at": utc_req(ln.counted_at),
    }


def cycle_count(c: CycleCount, *, show_expected: bool, with_lines: bool = True) -> dict[str, Any]:
    """``expected_qty`` / ``variance_qty`` are hidden (null) from a counter while the count is blind."""
    shown = show_expected or not c.blind
    lines = (
        [
            count_line(ln, show_expected=shown)
            for ln in CycleCountLine.objects.filter(cycle_count=c).order_by("counted_at", "id")[:1000]
        ]
        if with_lines
        else []
    )
    return {
        "cycle_count_id": str(c.pk),
        "count_no": c.count_no,
        "kind": c.kind,
        "status": c.status,
        "blind": c.blind,
        "scope_location_id": sid(c.scope_location_id),
        "scope_material_ids": [str(x) for x in (c.scope_material_ids or [])][:500],
        "lines": lines,
        "created_by": sid(c.created_by_id),
        "approved_by": sid(c.approved_by_id),
        "approved_at": utc(c.approved_at),
        "row_version": c.row_version,
    }


# =========================================================================================== quality
def hold(h: QualityHold) -> dict[str, Any]:
    return {
        "quality_hold_id": str(h.pk),
        "material_lot_id": str(h.lot_id),
        "kind": h.kind,
        "status": h.status,
        "reason": h.reason,
        "applied_by": sid(h.applied_by_id),
        "applied_at": utc_req(h.applied_at),
        "released_by": sid(h.released_by_id),
        "released_at": utc(h.released_at),
        "release_note": none_if_blank(h.release_note),
        "row_version": h.row_version,
    }


# =========================================================================================== reservations
def reservation(r: MaterialReservation) -> dict[str, Any]:
    return {
        "reservation_id": str(r.pk),
        "separation_id": str(r.separation_id),
        "separation_line_id": str(r.separation_line_id),
        "serial_id": str(r.serial_id),
        "material_id": str(r.material_id),
        "material_lot_id": str(r.lot_id),
        "location_id": str(r.location_id),
        "qty": q0(r.qty),
        "issued_qty": q0(r.issued_qty),
        "uom": r.uom_id,
        "state": r.state,
        "suspended": r.suspended_at is not None,
        "reserved_by": sid(r.reserved_by_id),
        "reserved_at": utc_req(r.reserved_at),
        "released_by": sid(r.released_by_id),
        "released_at": utc(r.released_at),
        "release_reason": none_if_blank(r.release_reason),
        "row_version": r.row_version,
    }


def separations(items: Sequence[Separation]) -> list[dict[str, Any]]:
    ids = [s.pk for s in items]
    lines: dict[Any, list[SeparationLine]] = defaultdict(list)
    for ln in SeparationLine.objects.filter(separation_id__in=ids).order_by("id"):
        lines[ln.separation_id].append(ln)
    line_ids = [ln.pk for group in lines.values() for ln in group]
    res: dict[Any, list[MaterialReservation]] = defaultdict(list)
    for r in MaterialReservation.objects.filter(separation_line_id__in=line_ids).order_by(
        "reserved_at", "id"
    ):
        res[r.separation_line_id].append(r)
    gap_of: dict[Any, str] = {}
    for g in GapCase.objects.filter(separation_line_id__in=line_ids).order_by("created_at", "id"):
        if g.state in GAP_OPEN or g.separation_line_id not in gap_of:
            gap_of[g.separation_line_id] = str(g.pk)
    out = []
    for s in items:
        rows = []
        for ln in lines.get(s.pk, [])[:500]:
            covered = issued = ZERO
            for r in res.get(ln.pk, []):
                issued += r.issued_qty
                covered += r.qty if r.state in COUNTED_ACTIVE else r.issued_qty
            rows.append(
                {
                    "separation_line_id": str(ln.pk),
                    "material_id": str(ln.material_id),
                    "material_role": ln.material_role_id,
                    "required_qty": q0(ln.required_qty),
                    "uom": ln.uom_id,
                    "bom_qty": q0(ln.bom_qty),
                    "bom_uom": ln.bom_uom_id,
                    "conversion_check": ln.conversion_check,
                    "reserved_qty": q0(covered),
                    "issued_qty": q0(issued),
                    "shortage_qty": q0(max(ln.required_qty - covered, ZERO)),
                    "state": ln.state,
                    "gap_case_id": gap_of.get(ln.pk),
                    "reservation_ids": [str(r.pk) for r in res.get(ln.pk, [])][:50],
                }
            )
        out.append(
            {
                "separation_id": str(s.pk),
                "separation_no": s.separation_no,
                "serial_id": str(s.serial_id),
                "technical_package_id": str(s.technical_package_id),
                "bom_revision_id": str(s.bom_revision_id),
                "required_grade_text": s.required_grade_text,
                "status": s.status,
                "lines": rows,
                "requested_by": sid(s.requested_by_id),
                "row_version": s.row_version,
            }
        )
    return out


def separation(s: Separation) -> dict[str, Any]:
    return separations([s])[0]


def eta(e: EtaRevision) -> dict[str, Any]:
    return {
        "eta_revision_id": str(e.pk),
        "supply_order_id": str(e.supply_order_id),
        "supply_order_line_id": sid(e.supply_order_line_id),
        "eta": e.eta.isoformat(),
        "basis": e.basis,
        "reason": e.reason,
        "recorded_by": sid(e.recorded_by_id),
        "recorded_at": utc_req(e.recorded_at),
        "supersedes_id": sid(e.supersedes_id),
    }


def gaps(items: Sequence[GapCase]) -> list[dict[str, Any]]:
    """ETA history = the ETA revisions of the supply orders that serve the GAP's requisitions (read only:
    an ETA never reduces ``qty_open``; only warehouse receipt allocations do, WH-04)."""
    ids = [g.pk for g in items]
    allocs: dict[Any, list[GapReceiptAllocation]] = defaultdict(list)
    for a in GapReceiptAllocation.objects.filter(gap_case_id__in=ids).order_by("allocated_at", "id"):
        allocs[a.gap_case_id].append(a)
    orders: dict[Any, set[Any]] = defaultdict(set)
    for gid, oid in SupplyOrderLine.objects.filter(purchase_requisition__gap_case_id__in=ids).values_list(
        "purchase_requisition__gap_case_id", "supply_order_id"
    ):
        orders[gid].add(oid)
    all_orders = {o for s in orders.values() for o in s}
    etas: dict[Any, list[EtaRevision]] = defaultdict(list)
    for e in EtaRevision.objects.filter(supply_order_id__in=all_orders).order_by("recorded_at", "seq", "id"):
        etas[e.supply_order_id].append(e)
    out = []
    for g in items:
        history = sorted(
            (e for o in orders.get(g.pk, set()) for e in etas.get(o, [])),
            key=lambda e: (e.recorded_at, e.seq, str(e.pk)),
        )
        out.append(
            {
                "gap_case_id": str(g.pk),
                "gap_no": g.gap_no,
                "serial_id": str(g.serial_id),
                "material_id": str(g.material_id),
                "separation_line_id": sid(g.separation_line_id),
                "qty_original": q0(g.qty_original),
                "qty_open": q0(g.qty_open),
                "uom": g.uom_id,
                "state": g.state,
                "latest_eta": history[-1].eta.isoformat() if history else None,
                "eta_revision_count": len(history),
                "eta_history": [eta(e) for e in history[-100:]],
                "receipt_allocations": [gap_allocation(a) for a in allocs.get(g.pk, [])[:100]],
                "supply_order_ids": sorted(str(o) for o in orders.get(g.pk, set()))[:20],
                "raised_by": sid(g.raised_by_id),
                "closed_by": sid(g.closed_by_id),
                "closed_at": utc(g.closed_at),
                "close_reason": none_if_blank(g.close_reason),
                "row_version": g.row_version,
            }
        )
    return out


def gap(g: GapCase) -> dict[str, Any]:
    return gaps([g])[0]


def gap_receipt_candidates(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """06.8 GAP allocation: the posted receipt entries that may still lower a GAP (page-19 dialog)."""
    return {
        "items": [
            {
                "receipt_id": str(r["entry"].receipt_id),
                "receipt_no": r["entry"].receipt.receipt_no,
                "receipt_entry_id": str(r["entry"].pk),
                "material_lot_id": str(r["entry"].lot_id),
                "lot_no": r["entry"].lot.lot_no,
                "received_at": utc_req(r["entry"].occurred_at),
                "qty_received": q0(r["entry"].qty),
                "qty_allocated": q0(r["allocated"]),
                "qty_unallocated": q0(r["unallocated"]),
                "uom": r["entry"].uom_id,
                "refusal": r["refusal"].value if r["refusal"] is not None else None,
            }
            for r in rows
        ]
    }


# =========================================================================================== requirement runs
def requirement_run(run: RequirementRun) -> dict[str, Any]:
    rows = RequirementRow.objects.filter(run=run).order_by(
        "material_id", "uom_id", "required_grade_text", "id"
    )
    return {
        "requirement_run_id": str(run.pk),
        "program_version_id": sid(run.program_version_id),
        "source_snapshot_id": sid(run.source_snapshot_id),
        "computed_at": utc_req(run.computed_at),
        "computed_by": sid(run.computed_by_id),
        "demand_as_of": utc_req(run.demand_as_of),
        "stock_as_of": utc_req(run.stock_as_of),
        "snapshot_as_of": utc(run.snapshot_as_of),
        "rule_version": run.rule_version,
        "rows": [
            {
                "material_id": str(r.material_id),
                "uom": r.uom_id,
                "required_grade_text": r.required_grade_text,
                "gross_qty": q0(r.gross_qty),
                "forecast_consumed_qty": q0(r.forecast_consumed_qty),
                "eligible_stock_qty": q0(r.eligible_stock_qty),
                "reserved_qty": q0(r.reserved_qty),
                "open_supply_qty": q0(r.open_supply_qty),
                "net_qty": q0(r.net_qty),
                "coverage": r.coverage,
                "problems": [str(x)[:64] for x in (r.problems or [])][:20],
            }
            for r in rows[:2000]
        ],
        "uncovered": [_uncovered(u) for u in (run.uncovered or [])][:2000],
    }


def _uncovered(u: Any) -> dict[str, Any]:
    u = u if isinstance(u, Mapping) else {}
    return {
        "forecast_line_id": u.get("forecast_line_id"),
        "serial_id": u.get("serial_id"),
        "reason": str(u.get("reason", ""))[:64],
    }
