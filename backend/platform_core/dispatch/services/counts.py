"""Blind counts of one location (DEC-131). The expected quantities are written by the submit; another person,
who neither started, counted nor submitted, decides. A count started by mistake is cancelled by its starter
before the first line. Every line raises the version of the count, so a submit never closes over a line that
the submitting person has not seen."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Q, Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.quality.product_models import QualityReleaseRecord

from .. import inputs
from ..commands import COUNT, Command, Outcome, edge, run
from ..models import FgLocation, FgLocationStatus
from ..refusals import R9, refuse
from ..stock_models import FgCount, FgCountLine, FgStockBalance, FgStockLedgerEntry
from .receipts import document_number

MAX_COUNT_LINES: Final = 500  # contract: maxItems of FgCount.lines
WARN_NOT_COUNTED: Final = "STOCK_NOT_COUNTED"


def start_count(
    caller: Caller,
    *,
    location_id: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        pk = inputs.uid(location_id, field="location_id")
        loc = cmd.lock_all(FgLocation, [pk])[pk]
        if loc.status != FgLocationStatus.ACTIVE:
            refuse(R9.STATE_NOT_ALLOWED, field="location_id", detail="the location is retired")
        c = cmd.create(FgCount, count_no=document_number("FC"), location=loc)
        cmd.record(c, "start", "started", new={"count_no": c.count_no})
        return Outcome.of(c)

    return run("startFgCount", arguments, work)


def record_count_line(
    caller: Caller,
    count_id: Any,
    *,
    serial_id: Any,
    qc_release_id: Any,
    counted_qty: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """What one person found of one release; 0 = nothing found. The same person may correct his line while the
    count is OPEN. The answer never says what the books expect."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        n = inputs.number(counted_qty, field="counted_qty", low=0)
        serial = inputs.uid(serial_id, field="serial_id")
        pk = inputs.uid(qc_release_id, field="qc_release_id")
        c = cmd.versioned(FgCount, count_id, expected_version, field="count_id")
        if c.state != "OPEN":
            refuse(R9.STATE_NOT_ALLOWED, field="count_id", detail="the count is not open any more")
        rel = QualityReleaseRecord.objects.filter(pk=pk).first()
        if rel is None:
            raise NotFound()
        if rel.serial_id != serial:
            refuse(R9.INVALID, field="serial_id", detail="not the serial of the release")
        lines = FgCountLine.objects.filter(count=c)
        line, old = lines.filter(qc_release=rel).first(), None
        if line is None:
            if lines.count() >= MAX_COUNT_LINES:
                refuse(R9.INVALID, field="count_id", detail=f"at most {MAX_COUNT_LINES} lines")
            line = cmd.create(
                FgCountLine, count=c, qc_release=rel, serial=rel.serial, counted_qty=n, counted_by_id=cmd.by
            )
        elif line.counted_by_id != cmd.by:
            refuse(R9.STATE_NOT_ALLOWED, field="qc_release_id", detail="only its counter corrects a line")
        else:
            old = {"counted_qty": line.counted_qty}
            cmd.update(line, counted_qty=n, counted_at=Now())
        cmd.update(c)
        new = {"line_id": str(line.pk), "qc_release_id": str(pk), "counted_qty": n}
        cmd.record(c, "record_line", "line_recorded", before=c.state, old=old, new=new)
        return Outcome.of(c)

    return run("recordFgCountLine", arguments, work)


def not_counted(c: FgCount) -> list[uuid.UUID]:
    """Releases with goods in the location that no line names. Nothing is posted for them."""
    named = FgCountLine.objects.filter(count=c).values("qc_release")
    rows = FgStockBalance.objects.filter(location=c.location_id, on_hand_qty__gt=0, qc_release__isnull=False)
    return list(
        rows.exclude(qc_release__in=named).order_by("qc_release").values_list("qc_release", flat=True)
    )


def _releases(cmd: Command, c: FgCount) -> list[FgCountLine]:
    """The lines in the order of their releases, which are locked first."""
    lines = list(FgCountLine.objects.filter(count=c).select_related("qc_release").order_by("qc_release"))
    locked = cmd.lock_all(QualityReleaseRecord, [ln.qc_release_id for ln in lines])
    for ln in lines:
        ln.qc_release = locked[ln.qc_release_id]
    return lines


def submit_count(
    caller: Caller,
    count_id: Any,
    *,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The database writes what the books expect now. Goods that nobody counted are a warning, not a zero."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        c = cmd.versioned(FgCount, count_id, expected_version, field="count_id")
        edge(COUNT, c.state, "SUBMITTED")
        if not _releases(cmd, c):
            refuse(R9.COUNT_EMPTY, field="count_id", detail="count at least one release")
        missed, before = not_counted(c), c.state
        cmd.step(COUNT, c, "SUBMITTED", submitted_by_id=cmd.by, submitted_at=Now())
        new = {"uncounted_release_ids": [str(pk) for pk in missed]}
        cmd.record(c, "submit", "submitted", before=before, new=new)
        return Outcome.of(c, warnings=[WARN_NOT_COUNTED] if missed else [])

    return run("submitFgCount", arguments, work)


def cancel_count(
    caller: Caller,
    count_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """A count started by mistake: only who started it, only before the first line. Nothing is posted and
    nobody has to agree; with a line the count is submitted and another person decides."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        c = cmd.versioned(FgCount, count_id, expected_version, field="count_id")
        if c.created_by_id != cmd.by:
            refuse(R9.STATE_NOT_ALLOWED, field="count_id", detail="only who started the count cancels it")
        edge(COUNT, c.state, "CANCELLED")
        if FgCountLine.objects.filter(count=c).exists():
            refuse(R9.STATE_NOT_ALLOWED, field="count_id", detail="the count has lines, submit it")
        before = c.state
        cmd.step(COUNT, c, "CANCELLED", cancelled_by_id=cmd.by, cancelled_at=Now(), cancel_reason=why)
        cmd.record(c, "cancel", "cancelled", before=before, reason=why)
        return Outcome.of(c)

    return run("cancelFgCount", arguments, work)


def _decider(cmd: Command, count_id: Any, expected_version: int | None, target: str) -> FgCount:
    c = cmd.versioned(FgCount, count_id, expected_version, field="count_id")
    counted = FgCountLine.objects.filter(count=c, counted_by_id=cmd.by).exists()
    if counted or cmd.by in (c.created_by_id, c.submitted_by_id):
        refuse(R9.APPROVER_IS_MAKER, field="count_id", detail="who counted does not decide")
    edge(COUNT, c.state, target)
    return c


def _checked(c: FgCount, ln: FgCountLine, diff: int) -> None:
    """The stock did not change since the submit, and the difference can be posted."""
    b = FgStockBalance.objects.filter(qc_release=ln.qc_release_id, location=c.location_id).first()
    here, picked = (b.on_hand_qty, b.picked_qty) if b else (0, 0)
    if here != ln.expected_qty:
        refuse(R9.COUNT_STALE, field="count_id", detail="the stock changed since the submit, count again")
    if diff < 0 and ln.counted_qty < picked:
        refuse(R9.STOCK_NOT_AVAILABLE, field="count_id", detail="missing pieces are picked for a shipment")
    if diff > 0:
        sums = FgStockLedgerEntry.objects.filter(qc_release=ln.qc_release_id).aggregate(
            out=Sum("qty", filter=Q(kind="COUNT_OUT")), back=Sum("qty", filter=Q(kind="COUNT_IN"))
        )
        if diff > (sums["out"] or 0) - (sums["back"] or 0):
            refuse(
                R9.COUNT_SURPLUS_NOT_RECEIVED,
                field="count_id",
                detail="pieces that no count took out are received with a receipt",
            )


def approve_count(
    caller: Caller,
    count_id: Any,
    *,
    reason: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Posts every difference. ``reason`` is required when there is one. A surplus only puts back what an
    earlier count took out; other pieces are received."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = None if reason is None else inputs.reason(reason)
        c = _decider(cmd, count_id, expected_version, "APPROVED")
        lines = [(ln, ln.counted_qty - (ln.expected_qty or 0)) for ln in _releases(cmd, c)]
        for ln, diff in lines:
            _checked(c, ln, diff)
        changed = [(ln, diff) for ln, diff in lines if diff]
        if changed and why is None:
            refuse(R9.REQUIRED, field="reason", detail="a difference is posted with a reason")
        before, posting = c.state, uuid.uuid4()
        cmd.step(COUNT, c, "APPROVED", decided_by_id=cmd.by, decided_at=Now(), decision_reason=why)
        for ln, diff in changed:
            kind, side = ("COUNT_IN", "to_location") if diff > 0 else ("COUNT_OUT", "from_location")
            place = {side: c.location}
            cmd.post(
                kind, ln.qc_release, abs(diff), transaction_id=posting, count_line=ln, reason=why, **place
            )
        cmd.record(c, "approve", "approved", before=before, reason=why or "")
        if changed:
            ids = {"id": posting, "count_id": c.pk, "location_id": c.location_id}
            differences = {str(ln.qc_release_id): diff for ln, diff in changed}
            cmd.record(
                c,
                "adjust",
                "adjusted",
                what=("fg.stock", ids),
                reason=why or "",
                new={"differences": differences},
            )
        cmd.settle()
        return Outcome.of(c)

    return run("approveFgCount", arguments, work)


def reject_count(
    caller: Caller,
    count_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Nothing is posted; the location is counted again with a new count."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        c = _decider(cmd, count_id, expected_version, "REJECTED")
        before = c.state
        cmd.step(COUNT, c, "REJECTED", decided_by_id=cmd.by, decided_at=Now(), decision_reason=why)
        cmd.record(c, "reject", "rejected", before=before, reason=why)
        return Outcome.of(c)

    return run("rejectFgCount", arguments, work)
