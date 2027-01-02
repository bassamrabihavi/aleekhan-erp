"""Reads of the stock side, in the style of :mod:`.reads`: ``query_*`` the permitted, filtered, ordered
records, ``*_views`` the views with the field names of the contract, ``list_*`` a page. Ids only, never a
person's name.

A view is information; every command checks again under its locks."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Final
from zoneinfo import ZoneInfo

from django.db import connection
from django.db.models import (
    BigIntegerField,
    Case,
    CharField,
    Exists,
    F,
    Func,
    OuterRef,
    Q,
    QuerySet,
    Value,
    When,
)

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.usecase import authorize
from platform_core.quality.product_models import QualityReleaseRecord

from .. import inputs, partners
from ..commands import ACTION
from ..delivery_models import DispatchReturn
from ..refusals import R9, refuse
from ..stock_models import (
    FgCount,
    FgCountLine,
    FgCountState,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from .counts import MAX_COUNT_LINES, not_counted
from .goods import blocked, dispatchable, dispatchable_per_release, store_goods
from .reads import _one, _page, _scoped

RECEIPT_STATES: Final = ["RECEIVED", "ERP_MATCHED", "DISCREPANCY", "RETURNED"]
_TEHRAN: Final = ZoneInfo("Asia/Tehran")


def _of(rows: QuerySet[Any], **ids: Any) -> QuerySet[Any]:
    """Narrow a list to the ids that were given."""
    given = {name: inputs.uid(value, field=f"{name}_id") for name, value in ids.items() if value is not None}
    return rows.filter(**given)


def _amount(function: str) -> Func:
    """A quantity function of the database for the release of the row."""
    return Func(F("pk"), function=f"public.{function}", output_field=BigIntegerField())


# ------------------------------------------------------------------------------------------- releases
def query_receivable_releases(caller: Caller, *, serial_id: Any = None) -> QuerySet[Any]:
    """Releases with goods that the store has not received: ACTIVE ones that can be received now, and held
    ones, which are shown and not received. Goods of a return are not received."""
    rows = _scoped(caller, "listReceivableReleases", QualityReleaseRecord).filter(
        state__in=("ACTIVE", "ON_HOLD"), customer_return_id=None
    )
    out: QuerySet[Any] = (
        _of(rows, serial=serial_id)
        .annotate(open_qty=_amount("phase08_receivable"), standing_qty=_amount("phase09_standing_receipts"))
        # nothing of a held release can be received, so its rest is what no standing receipt covers
        .filter(
            Q(open_qty__gt=0)
            | Q(state="ON_HOLD", standing_qty__lt=F("quantity") - F("closed_for_receipt_quantity"))
        )
        .select_related("serial", "grade")
        .order_by("released_at", "pk")
    )
    return out


def receivable_release_views(releases: Iterable[Any]) -> list[dict[str, Any]]:
    given = list(releases)
    left = {b: partners.batch_left(b) for b in {r.work_batch_id for r in given}}
    return [
        {
            "qc_release_id": r.pk,
            "batch_id": r.work_batch_id,
            "serial_id": r.serial_id,
            "serial_number": r.serial.serial_number,
            "actual_grade": r.grade.code,
            "released_qty": r.quantity - r.closed_for_receipt_quantity,
            "received_qty": r.standing_qty,
            "receivable_qty": min(r.open_qty, left[r.work_batch_id]) if r.state == "ACTIVE" else 0,
            "release_state": r.state,
        }
        for r in given
    ]


def list_receivable_releases(
    caller: Caller, *, serial_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    rows = query_receivable_releases(caller, serial_id=serial_id)
    return receivable_release_views(_page(rows, limit, offset))


# ------------------------------------------------------------------------------------------- receipts
def _with_state(rows: QuerySet[Any]) -> QuerySet[Any]:
    """The derived state of the contract: sent back is final, then an open discrepancy, then the document."""
    returned = Exists(DispatchReturn.objects.filter(receipt=OuterRef("pk")))
    short = FgReceiptDiscrepancy.objects.filter(
        qc_release=OuterRef("qc_release"), state="OPEN", goods_return=None
    )
    out: QuerySet[Any] = rows.annotate(
        derived_state=Case(
            When(returned, then=Value("RETURNED")),
            When(Exists(short), then=Value("DISCREPANCY")),
            When(erp_document_ref__isnull=False, then=Value("ERP_MATCHED")),
            default=Value("RECEIVED"),
            output_field=CharField(),
        )
    ).select_related("serial", "qc_release__grade")
    return out


def query_receipts(caller: Caller, *, serial_id: Any = None, state: Any = None) -> QuerySet[Any]:
    rows = _with_state(_of(_scoped(caller, "listFgReceipts", FgReceipt), serial=serial_id))
    if state is not None:
        rows = rows.filter(derived_state=inputs.choice(state, RECEIPT_STATES, field="state"))
    return rows.order_by("-counted_at", "pk")


def receipt_views(receipts: Iterable[Any]) -> list[dict[str, Any]]:
    return [
        {
            "receipt_id": r.pk,
            "receipt_no": r.receipt_no,
            "qc_release_id": r.qc_release_id,
            "batch_id": r.work_batch_id,
            "serial_id": r.serial_id,
            "serial_number": r.serial.serial_number,
            "actual_grade": r.qc_release.grade.code,
            "released_qty": r.qc_release.quantity,
            "counted_qty": r.counted_qty,
            "location_id": r.location_id,
            "erp_document_ref": r.erp_document_ref,
            "state": r.derived_state,
            "counted_by": r.counted_by_id,
            "counted_at": r.counted_at,
            "erp_matched_by": r.erp_matched_by_id,
            "row_version": r.row_version,
        }
        for r in receipts
    ]


def list_receipts(
    caller: Caller, *, serial_id: Any = None, state: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return receipt_views(_page(query_receipts(caller, serial_id=serial_id, state=state), limit, offset))


def get_receipt(caller: Caller, receipt_id: Any) -> dict[str, Any]:
    r = _one(caller, "getFgReceipt", FgReceipt, receipt_id, field="receipt_id")
    return receipt_views(_with_state(FgReceipt.objects.filter(pk=r.pk)))[0]


# ------------------------------------------------------------------------------------------- discrepancies
def query_discrepancies(caller: Caller, *, serial_id: Any = None) -> QuerySet[FgReceiptDiscrepancy]:
    """Open ones first (OPEN sorts before RESOLVED)."""
    rows = _scoped(caller, "listFgDiscrepancies", FgReceiptDiscrepancy).select_related("qc_release__serial")
    if serial_id is not None:
        rows = rows.filter(qc_release__serial=inputs.uid(serial_id, field="serial_id"))
    return rows.order_by("state", "-created_at", "pk")


def discrepancy_views(rows: Iterable[FgReceiptDiscrepancy]) -> list[dict[str, Any]]:
    return [
        {
            "discrepancy_id": d.pk,
            "qc_release_id": d.qc_release_id,
            "serial_id": d.qc_release.serial_id,
            "serial_number": d.qc_release.serial.serial_number,
            "released_qty": d.released_qty,
            "counted_qty": d.counted_qty,
            "state": d.state,
            "resolution": d.resolution,
            "reason": d.reason,
            "resolved_by": d.resolved_by_id,
            "row_version": d.row_version,
        }
        for d in rows
    ]


def list_discrepancies(
    caller: Caller, *, serial_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return discrepancy_views(_page(query_discrepancies(caller, serial_id=serial_id), limit, offset))


# ------------------------------------------------------------------------------------------- stock
def query_stock(
    caller: Caller, *, serial_id: Any = None, location_id: Any = None
) -> QuerySet[FgStockBalance]:
    """Places that hold something, also goods under a return."""
    rows = _of(_scoped(caller, "listFgStock", FgStockBalance), serial=serial_id, location=location_id)
    return (
        rows.filter(on_hand_qty__gt=0)
        .select_related("serial", "location", "qc_release__grade")
        .order_by("serial__serial_number", "pk")
    )


def stock_views(balances: Iterable[FgStockBalance]) -> list[dict[str, Any]]:
    """``dispatchable_qty`` is what one row can give at most. Rows of one release share the free pieces of the
    release, so their sum can be higher; :func:`get_summary` counts them once."""
    given = list(balances)
    goods = store_goods(b.qc_release_id for b in given if b.qc_release_id)
    out = []
    for b in given:
        why = blocked(b, goods)
        out.append(
            {
                "serial_id": b.serial_id,
                "serial_number": b.serial.serial_number,
                "qc_release_id": b.qc_release_id,
                "return_id": b.goods_return_id,
                "actual_grade": b.qc_release.grade.code if b.qc_release else None,
                "location_id": b.location_id,
                "on_hand_qty": b.on_hand_qty,
                "picked_qty": b.picked_qty,
                "dispatchable_qty": dispatchable(b, goods, why),
                "blocked_reasons": why,
            }
        )
    return out


def list_stock(
    caller: Caller, *, serial_id: Any = None, location_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return stock_views(
        _page(query_stock(caller, serial_id=serial_id, location_id=location_id), limit, offset)
    )


# ------------------------------------------------------------------------------------------- ledger
def query_ledger(caller: Caller, *, serial_id: Any = None) -> QuerySet[FgStockLedgerEntry]:
    rows = _of(_scoped(caller, "listFgLedger", FgStockLedgerEntry), serial=serial_id)
    return rows.select_related("serial").order_by("-recorded_at", "pk")


def ledger_views(entries: Iterable[FgStockLedgerEntry]) -> list[dict[str, Any]]:
    return [
        {
            "entry_id": e.pk,
            "transaction_id": e.transaction_id,
            "kind": e.kind,
            "serial_id": e.serial_id,
            "serial_number": e.serial.serial_number,
            "qc_release_id": e.qc_release_id,
            "return_id": e.goods_return_id,
            "qty": e.qty,
            "from_location_id": e.from_location_id,
            "to_location_id": e.to_location_id,
            "shipment_line_id": e.shipment_line_id,
            "reason": e.reason,
            "recorded_by": e.recorded_by_id,
            "recorded_at": e.recorded_at,
        }
        for e in entries
    ]


def list_ledger(
    caller: Caller, *, serial_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return ledger_views(_page(query_ledger(caller, serial_id=serial_id), limit, offset))


def get_posting(caller: Caller, operation: str, transaction_id: uuid.UUID) -> dict[str, Any]:
    """The answer of ``moveFgStock`` / ``issueBlockedStock``: the entries of one command, for who may run
    it."""
    authorize(caller, ACTION[operation])
    entries = (
        FgStockLedgerEntry.objects.filter(transaction_id=transaction_id)
        .select_related("serial")
        .order_by("pk")
    )
    if not entries:
        raise NotFound()
    return {"transaction_id": transaction_id, "entries": ledger_views(entries)}


# ------------------------------------------------------------------------------------------- counts
def query_counts(caller: Caller, *, state: Any = None) -> QuerySet[FgCount]:
    rows = _scoped(caller, "listFgCounts", FgCount)
    if state is not None:
        rows = rows.filter(state=inputs.choice(state, FgCountState.values, field="state"))
    return rows.order_by("-created_at", "pk")


def _uncounted(c: FgCount) -> list[uuid.UUID] | None:
    """Only while somebody has to decide about the count."""
    return not_counted(c)[:MAX_COUNT_LINES] if c.state == FgCountState.SUBMITTED else None


def count_views(counts: Iterable[FgCount]) -> list[dict[str, Any]]:
    """``expected_qty`` stays null while the count is OPEN (blind), and so does ``uncounted_release_ids``."""
    given = list(counts)
    lines: dict[uuid.UUID, list[FgCountLine]] = defaultdict(list)
    found = FgCountLine.objects.filter(count__in=given).select_related("serial")
    for ln in found.order_by("created_at", "pk"):
        lines[ln.count_id].append(ln)
    return [
        {
            "count_id": c.pk,
            "count_no": c.count_no,
            "state": c.state,
            "location_id": c.location_id,
            "lines": [
                {
                    "line_id": ln.pk,
                    "serial_id": ln.serial_id,
                    "serial_number": ln.serial.serial_number,
                    "qc_release_id": ln.qc_release_id,
                    "location_id": c.location_id,
                    "counted_qty": ln.counted_qty,
                    "expected_qty": ln.expected_qty,
                }
                for ln in lines[c.pk]
            ],
            "uncounted_release_ids": _uncounted(c),
            "started_by": c.created_by_id,
            "counted_by": sorted({ln.counted_by_id for ln in lines[c.pk]}),
            "decided_by": c.decided_by_id,
            "cancelled_by": c.cancelled_by_id,
            "cancelled_at": c.cancelled_at,
            "cancel_reason": c.cancel_reason,
            "row_version": c.row_version,
        }
        for c in given
    ]


def list_counts(caller: Caller, *, limit: int = 25, offset: int = 0) -> list[dict[str, Any]]:
    return count_views(_page(query_counts(caller), limit, offset))


def get_count(caller: Caller, count_id: Any) -> dict[str, Any]:
    return count_views([_one(caller, "getFgCount", FgCount, count_id, field="count_id")])[0]


def query_count_goods(caller: Caller, count_id: Any, *, serial_number: Any = None) -> QuerySet[Any]:
    """What a counter looks for, while the count is OPEN: the releases in the location, or with
    ``serial_number`` every release of that serial the store ever received, because goods are also found where
    the books do not have them. The quantity of a balance decides only whether it is listed."""
    c = _one(caller, "listFgCountGoods", FgCount, count_id, field="count_id")
    if c.state != FgCountState.OPEN:
        refuse(R9.STATE_NOT_ALLOWED, field="count_id", detail="the count is not open any more")
    rows = QualityReleaseRecord.objects.all()
    if serial_number is None:
        here = FgStockBalance.objects.filter(location=c.location_id, on_hand_qty__gt=0)
        rows = rows.filter(pk__in=here.filter(qc_release__isnull=False).values("qc_release"))
    else:
        received = FgReceipt.objects.filter(serial__serial_number=serial_number)
        rows = rows.filter(pk__in=received.values("qc_release"))
    return rows.select_related("serial", "grade").order_by("serial__serial_number", "pk")


def count_goods_views(releases: Iterable[Any]) -> list[dict[str, Any]]:
    """Blind: no quantity, and nothing that depends on one."""
    return [
        {
            "serial_id": r.serial_id,
            "serial_number": r.serial.serial_number,
            "qc_release_id": r.pk,
            "actual_grade": r.grade.code,
        }
        for r in releases
    ]


# ------------------------------------------------------------------------------------------- summary
_RECEIVABLE_SQL: Final = """
SELECT coalesce(sum(greatest(least(x.qty, public.phase07_finished(x.batch)
         - public.phase07_net_received(x.batch) - public.phase07_settled(x.batch, NULL)), 0)), 0)
  FROM (SELECT work_batch_id AS batch, sum(greatest(public.phase08_receivable(id), 0)) AS qty
          FROM public.quality_release_record
         WHERE state = 'ACTIVE' AND customer_return_id IS NULL AND id = ANY(%s)
         GROUP BY work_batch_id) x WHERE x.qty > 0
"""


def _today() -> tuple[dt.datetime, dt.datetime]:
    now = db_now()
    start = now.astimezone(_TEHRAN).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, now


def get_summary(caller: Caller) -> dict[str, Any]:
    """The figures of page 26. A receipt that was sent back is no receipt any more. Pieces of one batch or one
    release that several rows share are counted once."""
    releases = _scoped(caller, "getFgSummary", QualityReleaseRecord).filter(state="ACTIVE")
    with connection.cursor() as cur:
        cur.execute(_RECEIVABLE_SQL, [list(releases.values_list("pk", flat=True))])
        receivable = int(cur.fetchone()[0])

    balances = _scoped(caller, "getFgSummary", FgStockBalance).filter(
        on_hand_qty__gt=0, qc_release__isnull=False
    )
    rows = list(balances.select_related("location"))
    goods = store_goods(b.qc_release_id for b in rows)

    start, now = _today()
    receipts = _scoped(caller, "getFgSummary", FgReceipt).filter(
        ~Q(Exists(DispatchReturn.objects.filter(receipt=OuterRef("pk"))))
    )
    return {
        "receivable_qty": receivable,
        "dispatchable_qty": sum(dispatchable_per_release(rows, goods).values()),
        "open_discrepancies": _scoped(caller, "getFgSummary", FgReceiptDiscrepancy)
        .filter(state="OPEN")
        .count(),
        "receipts_today": receipts.filter(counted_at__gte=start).count(),
        "matched_receipts": receipts.filter(erp_document_ref__isnull=False).count(),
        "total_receipts": receipts.count(),
        "as_of": now,
    }
