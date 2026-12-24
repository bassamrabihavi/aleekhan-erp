"""Receipts of finished goods and their discrepancies. A receipt takes goods of an ACTIVE QC release into a
storage location: Production books it first, in the same transaction, then ``fg_receipt`` with the same id,
then its ledger entry (INV-09-13). Nothing here changes a receipt; a wrong one is sent back (second half)."""

from __future__ import annotations

import secrets
import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.jalali import jalali_year_tehran
from platform_core.quality.product_models import QualityReleaseRecord

from .. import inputs, partners
from ..commands import DISCREPANCY, Command, Outcome, run
from ..models import FgLocation, FgLocationKind, FgLocationStatus
from ..refusals import R9, refuse
from ..stock_models import ERP_REF_MAX, DiscrepancyResolution, FgReceipt, FgReceiptDiscrepancy

# RECEIPT_RETURNED is written by the system when the receipt is sent back
RESOLUTIONS: Final = [
    r.value for r in DiscrepancyResolution if r is not DiscrepancyResolution.RECEIPT_RETURNED
]


def document_number(prefix: str) -> str:
    """An interim, unique text like the shipment number: ``<prefix>-<Jalali year>-<10 hex>``."""
    return f"{prefix}-{jalali_year_tehran(db_now()):04d}-{secrets.token_hex(5).upper()}"


def release_state(release: QualityReleaseRecord, *, field: str = "qc_release_id") -> None:
    """Refuse goods whose release does not stand."""
    if release.state == "ON_HOLD":
        refuse(R9.QC_HOLD_ACTIVE, field=field)
    if release.state != "ACTIVE":
        refuse(R9.QC_RELEASE_NOT_ACTIVE, field=field)


def _facts(r: FgReceipt) -> tuple[str, dict[str, Any]]:
    ids = {"id": r.pk, "qc_release_id": r.qc_release_id, "serial_id": r.serial_id}
    return "fg.receipt", {**ids, "work_batch_id": r.work_batch_id}


def post_receipt(
    caller: Caller,
    *,
    qc_release_id: Any,
    counted_qty: Any,
    location_id: Any,
    final_count: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """What was counted, never more than QC released and the batch can give. ``final_count``: nothing more is
    coming, so a shortfall opens a discrepancy (DEC-126)."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        qty = inputs.number(counted_qty, field="counted_qty")
        final = inputs.flag(final_count, field="final_count")
        place = inputs.uid(location_id, field="location_id")
        pk = inputs.uid(qc_release_id, field="qc_release_id")
        batch = QualityReleaseRecord.objects.filter(pk=pk).values_list("work_batch_id", flat=True).first()
        if batch is None:
            raise NotFound()
        cmd.goods(batch)
        rel = cmd.lock_all(QualityReleaseRecord, [pk])[pk]
        if rel.customer_return_id is not None:
            refuse(
                R9.STATE_NOT_ALLOWED,
                field="qc_release_id",
                detail="goods of a return enter stock when the return is closed",
            )
        release_state(rel)
        loc = cmd.lock_all(FgLocation, [place])[place]
        if loc.kind != FgLocationKind.STORAGE:
            refuse(R9.LOCATION_IN_QUARANTINE, field="location_id")
        if loc.status != FgLocationStatus.ACTIVE:
            refuse(R9.STATE_NOT_ALLOWED, field="location_id", detail="the location is retired")
        if qty > partners.receivable(rel):
            refuse(R9.RECEIPT_EXCEEDS_RELEASE, field="counted_qty")

        rid = uuid.uuid4()
        partners.book_receipt(cmd, rel, rid, qty)
        rec = cmd.create(
            FgReceipt,
            id=rid,
            receipt_no=document_number("FR"),
            qc_release=rel,
            serial_id=rel.serial_id,
            work_batch_id=rel.work_batch_id,
            counted_qty=qty,
            final_count=final,
            location=loc,
            counted_by_id=cmd.by,
        )
        cmd.post("RECEIPT", rel, qty, transaction_id=uuid.uuid4(), to_location=loc, receipt=rec)
        cmd.record(
            rec,
            "post",
            "confirmed",
            what=_facts(rec),
            new={
                "receipt_no": rec.receipt_no,
                "counted_qty": qty,
                "final_count": final,
                "location": str(place),
            },
        )
        if final:
            _open_discrepancy(cmd, rel)
        cmd.settle()
        return Outcome(rec.pk, "RECEIVED", rec.row_version)

    return run("postFgReceipt", arguments, work)


def _open_discrepancy(cmd: Command, rel: QualityReleaseRecord) -> None:
    """At most one OPEN per release; it keeps the quantities of its opening."""
    if partners.number("public.phase08_receivable(%s)", rel.pk) <= 0:
        return
    if FgReceiptDiscrepancy.objects.filter(qc_release=rel, state="OPEN", goods_return=None).exists():
        return
    d = cmd.create(
        FgReceiptDiscrepancy,
        qc_release=rel,
        released_qty=rel.quantity - rel.closed_for_receipt_quantity,
        counted_qty=partners.number("public.phase09_standing_receipts(%s)", rel.pk),
        counted_by_id=cmd.by,
    )
    cmd.record(d, "open", "opened", new={"released_qty": d.released_qty, "counted_qty": d.counted_qty})


def match_receipt_document(
    caller: Caller,
    receipt_id: Any,
    *,
    erp_document_ref: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The Rahkaran receipt number, once. Nothing waits for it (DEC-107)."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        ref = inputs.text(erp_document_ref, field="erp_document_ref", max_len=ERP_REF_MAX)
        rec = cmd.versioned(FgReceipt, receipt_id, expected_version, field="receipt_id")
        if rec.erp_document_ref is not None:
            refuse(R9.STATE_NOT_ALLOWED, field="erp_document_ref", detail="the number is recorded once")
        cmd.update(rec, erp_document_ref=ref, erp_matched_by_id=cmd.by, erp_matched_at=Now())
        cmd.record(rec, "match_document", "document_matched", what=_facts(rec), new={"erp_document_ref": ref})
        return Outcome(rec.pk, "ERP_MATCHED", rec.row_version)

    return run("matchReceiptDocument", arguments, work)


def resolve_discrepancy(
    caller: Caller,
    discrepancy_id: Any,
    *,
    resolution: Any,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Say what became of the missing pieces. It moves no stock: found goods are received first, with a
    receipt. Nobody who counted goods of the release answers."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        answer = inputs.choice(resolution, RESOLUTIONS, field="resolution")
        why = inputs.reason(reason)
        pk = inputs.uid(discrepancy_id, field="discrepancy_id")
        rel = FgReceiptDiscrepancy.objects.filter(pk=pk).values_list("qc_release_id", flat=True).first()
        if rel is None:
            raise NotFound()
        cmd.lock_all(QualityReleaseRecord, [rel])
        d = cmd.versioned(FgReceiptDiscrepancy, pk, expected_version, field="discrepancy_id")
        counted = FgReceipt.objects.filter(qc_release_id=rel, counted_by_id=cmd.by).exists()
        if counted or cmd.by in (d.counted_by_id, d.created_by_id):
            refuse(R9.APPROVER_IS_MAKER, field="discrepancy_id", detail="who counted does not resolve")
        if d.state == "OPEN" and answer == DiscrepancyResolution.GOODS_FOUND:
            received = partners.number("public.phase09_standing_receipts(%s)", rel)
            if d.goods_return_id is not None or received <= d.counted_qty:
                refuse(R9.GOODS_NOT_RECEIVED, field="resolution", detail="found goods are received first")
        before = d.state
        cmd.step(
            DISCREPANCY,
            d,
            "RESOLVED",
            resolution=answer,
            reason=why,
            resolved_by_id=cmd.by,
            resolved_at=Now(),
        )
        cmd.record(d, "resolve", "resolved", before=before, reason=why, new={"resolution": answer})
        return Outcome.of(d)

    return run("resolveFgDiscrepancy", arguments, work)
