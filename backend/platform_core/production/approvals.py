"""Two permissions that another person gives (07.3 part B): running one order on several lines (DEC-114 (a))
and making scrapped units again (DEC-115 (a)). The requester never decides; the decider signs in freshly
(MFA, forced by the permission)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, NotFound
from platform_core.engine.uow import UnitOfWork

from .batches import active_line, find_batch
from .book import pieces
from .models import (
    LineSplitOperation,
    LineSplitRequest,
    LineSplitShare,
    ProductionPosting,
    ReplacementRequest,
    WorkBatch,
    WorkOrder,
)
from .p7common import (
    authorize,
    batch_scope,
    changing,
    check_version,
    edge7,
    has_action,
    ids,
    not_same,
    once,
    order_scope,
    policy_in_force,
    reason7,
    record7,
    uuid7,
    uuids7,
    yes_no,
)
from .refusals import R7, refuse
from .store import Info, Store

SPLIT_ASK: Final = "production.line_split.request"
SPLIT_DECIDE: Final = "production.line_split.approve"
AGAIN_ASK: Final = "production.replacement.request"
AGAIN_DECIDE: Final = "production.replacement.approve"


# ------------------------------------------------------------------------------------------- line split
def _split_event(
    uow: UnitOfWork, r: LineSplitRequest, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    r.refresh_from_db()
    record7(
        uow,
        "production.line_split",
        verb,
        event,
        r,
        {"line_split_request_id": r.pk, "work_order_id": r.work_order_id, "status": r.status},
        before={"status": before} if before else None,
        after={"status": r.status},
        reason=reason,
    )


def _shares(values: Any) -> dict[uuid.UUID, int]:
    if isinstance(values, (str, bytes, Mapping)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field="shares")
    out: dict[uuid.UUID, int] = {}
    for i, v in enumerate(values):
        at = f"shares[{i}]"
        if not isinstance(v, Mapping) or set(v) != {"line_id", "qty"}:
            refuse(R7.INVALID, field=at)
        line = active_line(v["line_id"], field=f"{at}.line_id").pk
        if line in out:
            refuse(R7.INVALID, field=f"{at}.line_id", detail="a line is listed twice")
        out[line] = pieces(v["qty"], field=f"{at}.qty")
    if len(out) < 2:
        refuse(R7.INVALID, field="shares", detail="a line split names at least two lines")
    return out


def request_line_split(
    caller: Caller,
    work_order_id: Any,
    *,
    opc_operation_ids: Any,
    shares: Any,
    reason: Any,
    idempotency_key: str,
    source_batch_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> LineSplitRequest:
    """``shares``: how many planned units each line gets, together not above the order."""
    has_action(caller, SPLIT_ASK)
    order = WorkOrder.objects.filter(pk=uuid7(work_order_id, field="work_order_id")).first()
    if order is None:
        raise NotFound()
    authorize(caller, SPLIT_ASK, order_scope(order.pk))
    wanted, why = uuids7(opc_operation_ids, field="opc_operation_ids"), reason7(reason)
    given = _shares(shares)
    source = None if source_batch_id is None else uuid7(source_batch_id, field="source_batch_id")

    def act(uow: UnitOfWork, posting: ProductionPosting) -> LineSplitRequest:
        policy_in_force().require("DEC-114")
        s = Store(order.pk)
        if s.book.closed:
            refuse(R7.WORK_ORDER_CLOSED)
        if set(wanted) - {o.id for o in s.facts.ops}:
            refuse(R7.INVALID, field="opc_operation_ids", detail="not an operation of the pinned OPC")
        if source is not None:
            s.book._live(s.batch_no(source))
        if sum(given.values()) > s.book.quantity:
            refuse(R7.BATCH_QTY_EXCEEDS_ORDER, field="shares")
        row = LineSplitRequest.objects.create(
            pk=posting.pk,
            work_order=order,
            source_batch_id=source,
            reason=why,
            requested_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        for line, qty in given.items():
            LineSplitShare.objects.create(line_split_request=row, line_id=line, qty=qty)
        for o in wanted:
            LineSplitOperation.objects.create(line_split_request=row, opc_operation_id=o)
        _split_event(uow, row, "request", "requested", reason=why)
        return row

    return once(
        caller,
        command="requestLineSplit",
        order_id=order.pk,
        key=idempotency_key,
        content={
            "operations": sorted(ids(wanted)),
            "shares": sorted([str(line), qty] for line, qty in given.items()),
            "source_batch_id": source and str(source),
            "reason": why,
        },
        may=lambda: authorize(caller, SPLIT_ASK, order_scope(order.pk)),
        act=act,
        again=lambda posting: LineSplitRequest.objects.get(pk=posting.pk),
        request_id=request_id,
    )


def _find_split(caller: Caller, action: str, line_split_request_id: Any) -> LineSplitRequest:
    has_action(caller, action)
    pk = uuid7(line_split_request_id, field="line_split_request_id")
    row = LineSplitRequest.objects.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    authorize(caller, action, order_scope(row.work_order_id))
    return row


def decide_line_split(
    caller: Caller,
    line_split_request_id: Any,
    *,
    approve: bool,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> LineSplitRequest:
    row, why = _find_split(caller, SPLIT_DECIDE, line_split_request_id), reason7(reason)
    yes_no(approve, field="approve")

    def may() -> None:
        authorize(caller, SPLIT_DECIDE, order_scope(row.work_order_id))

    with changing(caller, row.work_order_id, may, request_id) as uow:
        policy_in_force().require("DEC-114")
        row.refresh_from_db()
        check_version(row, expected_version)
        new = "APPROVED" if approve else "REJECTED"
        edge7("production_line_split_request", row.status, new)
        not_same(caller, row.requested_by_id, R7.APPROVER_IS_REQUESTER)
        if WorkOrder.objects.get(pk=row.work_order_id).status == "CLOSED":
            refuse(R7.WORK_ORDER_CLOSED)
        LineSplitRequest.objects.filter(pk=row.pk).update(
            status=new,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _split_event(uow, row, "approve" if approve else "reject", "decided", "REQUESTED", why)
    return row


def withdraw_line_split(
    caller: Caller,
    line_split_request_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> LineSplitRequest:
    """By the requester himself, before the decision."""
    row, why = _find_split(caller, SPLIT_ASK, line_split_request_id), reason7(reason)

    def may() -> None:
        authorize(caller, SPLIT_ASK, order_scope(row.work_order_id))
        if row.requested_by_id != caller.user_id:
            raise AccessDenied("only the requester withdraws his request")

    with changing(caller, row.work_order_id, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        edge7("production_line_split_request", row.status, "WITHDRAWN")
        LineSplitRequest.objects.filter(pk=row.pk).update(
            status="WITHDRAWN", updated_by_id=caller.user_id, updated_at=Now()
        )
        _split_event(uow, row, "withdraw", "withdrawn", "REQUESTED", why)
    return row


# ------------------------------------------------------------------------------------------- replacement
def _again_event(
    uow: UnitOfWork, q: ReplacementRequest, verb: str, event: str, before: str, reason: str
) -> None:
    q.refresh_from_db()
    serial = WorkBatch.objects.values_list("serial_id", flat=True).get(pk=q.batch_operation.work_batch_id)
    record7(
        uow,
        "production.replacement",
        verb,
        event,
        q,
        {"replacement_request_id": q.pk, "serial_id": serial},
        before={"status": before} if before else None,
        after={"status": q.status, "qty": q.qty},
        reason=reason,
    )


def request_replacement(
    caller: Caller,
    work_batch_id: Any,
    *,
    scrap_entry_ids: Any,
    qty: Any,
    needs_material: Any,
    reason: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> ReplacementRequest:
    """Ask to make ``qty`` scrapped units of one operation again. ``needs_material`` is a note for the
    Warehouse; what follows from it is part of DEC-122."""
    batch = find_batch(caller, AGAIN_ASK, work_batch_id)
    scrap, why = uuids7(scrap_entry_ids, field="scrap_entry_ids"), reason7(reason)
    if not isinstance(needs_material, bool):
        refuse(R7.INVALID, field="needs_material")

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReplacementRequest:
        s = Store(batch.work_order_id)
        i = s.batch_no(batch.pk)
        named = [s.number(s.entries, e, field="scrap_entry_ids") for e in scrap]
        if any(s.book.current(s.book.entries[e].batch).id != i for e in named):
            refuse(R7.INVALID, field="scrap_entry_ids", detail="scrap of another batch")
        s.book.request_replacement(named, qty, requested_by=caller.user_id, key=posting.posting_key)
        info = Info(needs_material=needs_material, request_reason=why, request_id=posting.pk)
        s.save_requests(caller.user_id, info)
        row = ReplacementRequest.objects.get(pk=posting.pk)
        _again_event(uow, row, "request", "requested", "", why)
        return row

    return once(
        caller,
        command="requestReplacement",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "work_batch_id": str(batch.pk),
            "scrap_entry_ids": sorted(ids(scrap)),
            "qty": qty,
            "needs_material": needs_material,
            "reason": why,
        },
        may=lambda: authorize(caller, AGAIN_ASK, batch_scope(batch.pk)),
        act=act,
        again=lambda posting: ReplacementRequest.objects.get(pk=posting.pk),
        request_id=request_id,
    )


def _decide(
    caller: Caller,
    replacement_request_id: Any,
    outcome: str,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None,
) -> ReplacementRequest:
    has_action(caller, AGAIN_DECIDE)
    pk = uuid7(replacement_request_id, field="replacement_request_id")
    row = ReplacementRequest.objects.select_related("batch_operation__work_batch").filter(pk=pk).first()
    if row is None:
        raise NotFound()
    batch, why = row.batch_operation.work_batch, reason7(reason)

    def may() -> None:
        authorize(caller, AGAIN_DECIDE, batch_scope(batch.pk))

    with changing(caller, batch.work_order_id, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        before = row.status
        s = Store(batch.work_order_id)
        n = s.number(s.requests, row.pk, field="replacement_request_id")
        if outcome == "CANCELLED":
            s.book.cancel_replacement(n)
        else:
            s.book.decide_replacement(n, outcome == "APPROVED", decided_by=caller.user_id)
        s.save_requests(caller.user_id, Info(decision_reason=why))
        verb = {"APPROVED": "approve", "REJECTED": "reject", "CANCELLED": "cancel"}[outcome]
        _again_event(uow, row, verb, outcome.lower(), before, why)
    return row


def approve_replacement(
    caller: Caller, replacement_request_id: Any, *, reason: Any, expected_version: int, request_id: Any = None
) -> ReplacementRequest:
    return _decide(caller, replacement_request_id, "APPROVED", reason, expected_version, request_id)


def reject_replacement(
    caller: Caller, replacement_request_id: Any, *, reason: Any, expected_version: int, request_id: Any = None
) -> ReplacementRequest:
    return _decide(caller, replacement_request_id, "REJECTED", reason, expected_version, request_id)


def cancel_replacement(
    caller: Caller, replacement_request_id: Any, *, reason: Any, expected_version: int, request_id: Any = None
) -> ReplacementRequest:
    """An approval is taken back while nothing was made with it."""
    return _decide(caller, replacement_request_id, "CANCELLED", reason, expected_version, request_id)
