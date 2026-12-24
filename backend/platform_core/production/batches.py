"""Batches: create, line, route decision, split, merge (07.3 part B, discovery 7.3.1, 8 and 9).

A supervisor acts on the batches of his line only: he must cover the lines an operation leaves and the line
it goes to. Creating, splitting and merging move quantities and carry a permanent key; the line and the route
are guarded by the version of their record.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from typing import Any

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.resources.models import LineInstance

from .handed import not_handed_over
from .models import (
    BatchOperation,
    BatchTransfer,
    LineSplitRequest,
    ProductionActivity,
    ProductionPosting,
    WorkBatch,
    WorkOrder,
)
from .p7common import (
    authorize,
    batch_scope,
    changing,
    check_version,
    has_action,
    ids,
    line_scope,
    live_serial,
    once,
    reason7,
    record7,
    text7,
    uuid7,
    uuids7,
)
from .refusals import R7, refuse
from .route import Decision
from .store import Info, Store

MANAGE = "production.batch.manage"
_RES = "production.batch"


def find_batch(caller: Caller, action: str, work_batch_id: Any, *, field: str = "work_batch_id") -> WorkBatch:
    """The batch in the scope of the caller; unknown and out of scope are the same answer."""
    has_action(caller, action)
    row = WorkBatch.objects.filter(pk=uuid7(work_batch_id, field=field)).first()
    if row is None:
        raise NotFound()
    authorize(caller, action, batch_scope(row.pk))
    return row


def find_operation(caller: Caller, action: str, batch_operation_id: Any) -> BatchOperation:
    """The operation of a batch, on a line of the caller."""
    has_action(caller, action)
    pk = uuid7(batch_operation_id, field="batch_operation_id")
    row = BatchOperation.objects.select_related("work_batch").filter(pk=pk).first()
    if row is None:
        raise NotFound()
    authorize(caller, action, line_scope(row.line_id))
    return row


def active_line(line_id: Any, *, field: str = "line_id") -> LineInstance:
    row = LineInstance.objects.filter(pk=uuid7(line_id, field=field), status="ACTIVE").first()
    if row is None:
        refuse(R7.INVALID, field=field, detail="no such active line")
    return row


def no_open_handover(work_batch_ids: Iterable[uuid.UUID]) -> None:
    """The line of a batch does not change, and it is not merged, while a handover waits for its receiver."""
    if BatchTransfer.objects.filter(work_batch_id__in=list(work_batch_ids), status="PROPOSED").exists():
        refuse(
            R7.STATE_NOT_ALLOWED, detail="a handover of the batch is open; it is received or withdrawn first"
        )


def batch_event(
    uow: UnitOfWork, batch: WorkBatch, verb: str, event: str, *, reason: str = "", **after: Any
) -> None:
    batch.refresh_from_db()
    payload = {"work_batch_id": batch.pk, "serial_id": batch.serial_id}
    record7(uow, _RES, verb, event, batch, payload, after=after or None, reason=reason)


# ------------------------------------------------------------------------------------------- create
def _decisions(values: Any) -> dict[uuid.UUID, tuple[Decision, str]]:
    if isinstance(values, (str, bytes, Mapping)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field="route_decisions")
    out: dict[uuid.UUID, tuple[Decision, str]] = {}
    for i, v in enumerate(values):
        at = f"route_decisions[{i}]"
        if not isinstance(v, Mapping) or set(v) != {"opc_operation_id", "decision", "reason"}:
            refuse(R7.INVALID, field=at)
        op = uuid7(v["opc_operation_id"], field=f"{at}.opc_operation_id")
        if op in out or v["decision"] not in Decision.__members__:
            refuse(R7.INVALID, field=f"{at}.decision")
        out[op] = (Decision(v["decision"]), reason7(v["reason"], field=f"{at}.reason"))
    return out


def create_batch(
    caller: Caller,
    work_order_id: Any,
    *,
    planned_qty: Any,
    idempotency_key: str,
    line_id: Any = None,
    route_decisions: Any = (),
    request_id: uuid.UUID | None = None,
) -> WorkBatch:
    """``line_id``: the line of all its operations; without it they are assigned later. ``route_decisions``:
    a route with alternatives needs the choice at once (``ALTERNATIVE_NOT_CHOSEN``)."""
    has_action(caller, MANAGE)
    line = None if line_id is None else uuid7(line_id, field="line_id")

    def may() -> None:
        authorize(caller, MANAGE, line_scope(line))

    may()
    chosen = _decisions(route_decisions)
    order = WorkOrder.objects.filter(pk=uuid7(work_order_id, field="work_order_id")).first()
    if order is None:
        raise NotFound()

    def result(posting: ProductionPosting) -> WorkBatch:
        return WorkBatch.objects.get(pk=posting.pk)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> WorkBatch:
        s = Store(order.pk)
        live_serial(order.serial_id)
        i = s.book.create_batch(planned_qty, s.facts, {o: d for o, (d, _) in chosen.items()})
        lines: dict[uuid.UUID, uuid.UUID] = {}
        if line is not None:
            active_line(line)
            lines = {o.id: line for o in s.facts.ops}  # type: ignore[misc]
            s.check_lines({(i, o): line for o in lines})
        reasons = {o: why for o, (_, why) in chosen.items()}
        s.save(posting, Info(lines=lines, decision_reasons=reasons, batch_id=posting.pk))
        new = result(posting)
        batch_event(uow, new, "create", "created", planned_qty=new.planned_qty, line_id=line and str(line))
        return new

    return once(
        caller,
        command="createWorkBatch",
        order_id=order.pk,
        key=idempotency_key,
        content={
            "planned_qty": planned_qty,
            "line_id": line and str(line),
            "decisions": sorted([str(o), str(d), why] for o, (d, why) in chosen.items()),
        },
        may=may,
        act=act,
        again=result,
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- line and route
def assign_batch_line(
    caller: Caller,
    work_batch_id: Any,
    *,
    line_id: Any,
    batch_operation_ids: Any,
    expected_version: int,
    reason: Any = "",
    request_id: uuid.UUID | None = None,
) -> WorkBatch:
    """One operation of an order stands on one line, unless an approved line split covers all its lines
    (P07-INV-07). With running work or, without such a split, with units, the line stays (REV-0992)."""
    batch = find_batch(caller, MANAGE, work_batch_id)
    line = active_line(line_id)
    wanted = uuids7(batch_operation_ids, field="batch_operation_ids")
    why = text7(reason, field="reason")

    def may() -> None:
        found = dict(BatchOperation.objects.filter(work_batch=batch).values_list("pk", "line_id"))
        if set(wanted) - set(found):
            refuse(R7.INVALID, field="batch_operation_ids", detail="not an operation of this batch")
        for one in {line.pk, *(found[o] for o in wanted)}:
            authorize(caller, MANAGE, line_scope(one))

    with changing(caller, batch.work_order_id, may, request_id) as uow:
        batch.refresh_from_db()
        check_version(batch, expected_version)
        s = Store(batch.work_order_id)
        i = s.batch_no(batch.pk)
        s.book._live(i)
        no_open_handover([batch.pk])
        moved = [o for o in wanted if s.rows[i][s.place(o)[1]].line_id != line.pk]
        if not moved:
            refuse(R7.INVALID, field="line_id", detail="the operations stand on this line already")
        not_handed_over(s, i, moved)
        s.check_lines({s.place(o): line.pk for o in moved})
        for o in moved:
            row = BatchOperation.objects.select_related("station").get(pk=o)
            stays = row.station is not None and row.station.line_id == line.pk
            BatchOperation.objects.filter(pk=o).update(
                line=line, station=row.station if stays else None, updated_at=Now()
            )
        WorkBatch.objects.filter(pk=batch.pk).update(updated_by_id=caller.user_id, updated_at=Now())
        batch_event(
            uow,
            batch,
            "assign_line",
            "line_assigned",
            reason=why,
            line_id=str(line.pk),
            operations=ids(moved),
        )
    return batch


def decide_route(
    caller: Caller,
    batch_operation_id: Any,
    *,
    decision: Any,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> BatchOperation:
    """EXECUTE or SKIP an optional operation or a member of an alternative group, before its first unit."""
    op = find_operation(caller, MANAGE, batch_operation_id)
    if decision not in Decision.__members__:
        refuse(R7.INVALID, field="decision")
    why, batch = reason7(reason), op.work_batch

    def may() -> None:
        find_operation(caller, MANAGE, op.pk)

    with changing(caller, batch.work_order_id, may, request_id) as uow:
        op.refresh_from_db()
        check_version(op, expected_version)
        s = Store(batch.work_order_id)
        i, o = s.place(op.pk)
        s.book.decide_route(i, o, Decision(decision))
        s.check_lines({(i, x): row.line_id for x, row in s.rows[i].items() if row.line_id is not None})
        s.save_route(caller.user_id, Info(decision_reasons={o: why}))
        op.refresh_from_db()
        batch_event(
            uow,
            batch,
            "decide_route",
            "route_decided",
            reason=why,
            batch_operation_id=str(op.pk),
            decision=str(decision),
        )
    return op


# ------------------------------------------------------------------------------------------- split and merge
def _approved_split(request_id: uuid.UUID, order_id: uuid.UUID) -> None:
    if not LineSplitRequest.objects.filter(pk=request_id, work_order_id=order_id, status="APPROVED").exists():
        refuse(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL, field="line_split_request_id")


def split_batch(
    caller: Caller,
    work_batch_id: Any,
    *,
    qty: Any,
    completed_operation_ids: Any,
    reason: Any,
    expected_version: int,
    idempotency_key: str,
    line_split_request_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> WorkBatch:
    """Units that passed exactly ``completed_operation_ids`` (operations of this batch) go into a new batch
    on the same lines. ``line_split_request_id``: the split serves this approved line split; the lines are
    then set with :func:`assign_batch_line`."""
    batch = find_batch(caller, MANAGE, work_batch_id)
    done = uuids7(completed_operation_ids, field="completed_operation_ids", required=False)
    why = reason7(reason)
    asked = (
        None if line_split_request_id is None else uuid7(line_split_request_id, field="line_split_request_id")
    )

    def act(uow: UnitOfWork, posting: ProductionPosting) -> WorkBatch:
        batch.refresh_from_db()
        check_version(batch, expected_version)
        s = Store(batch.work_order_id)
        i = s.batch_no(batch.pk)
        places = [s.place(o) for o in done]
        if any(b != i for b, _ in places):
            refuse(R7.INVALID, field="completed_operation_ids", detail="not an operation of this batch")
        if asked is not None:
            _approved_split(asked, batch.work_order_id)
        s.book.split(
            i,
            qty,
            [o for _, o in places],
            key=posting.posting_key,
            to_other_line=asked is not None,
            line_split_approved=asked is not None,
        )
        s.save(posting, Info(link_reason=why, line_split_request_id=asked, batch_id=posting.pk))
        new = WorkBatch.objects.get(pk=posting.pk)
        record7(
            uow,
            _RES,
            "split",
            "split",
            new,
            {
                "source_work_batch_id": batch.pk,
                "target_work_batch_id": new.pk,
                "line_split_request_id": asked,
            },
            after={"qty": new.planned_qty, "completed_operation_ids": ids(done)},
            reason=why,
        )
        return new

    return once(
        caller,
        command="splitWorkBatch",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "work_batch_id": str(batch.pk),
            "qty": qty,
            "completed_operation_ids": sorted(ids(done)),
            "reason": why,
            "line_split_request_id": asked and str(asked),
        },
        may=lambda: authorize(caller, MANAGE, batch_scope(batch.pk)),
        act=act,
        again=lambda posting: WorkBatch.objects.get(pk=posting.pk),
        request_id=request_id,
    )


def merge_batches(
    caller: Caller,
    work_batch_id: Any,
    *,
    other_batch_ids: Any,
    reason: Any,
    expected_version: int,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> WorkBatch:
    """The other batches go into this one. Work that is running or paused, or another line, stops it."""
    target = find_batch(caller, MANAGE, work_batch_id)
    others = uuids7(other_batch_ids, field="other_batch_ids")
    why = reason7(reason)
    sources = [find_batch(caller, MANAGE, o, field="other_batch_ids") for o in others]
    if any(b.work_order_id != target.work_order_id for b in sources):
        refuse(R7.INVALID, field="other_batch_ids", detail="not a batch of this work order")

    def may() -> None:
        for b in (target, *sources):
            authorize(caller, MANAGE, batch_scope(b.pk))

    def act(uow: UnitOfWork, posting: ProductionPosting) -> WorkBatch:
        target.refresh_from_db()
        check_version(target, expected_version)
        s = Store(target.work_order_id)
        t, numbers = s.batch_no(target.pk), [s.batch_no(b.pk) for b in sources]
        no_open_handover([target.pk, *(b.pk for b in sources)])
        busy = ProductionActivity.objects.filter(batch_operation__work_batch__in=[target, *sources])
        running = {
            s.batch_no(b)
            for b in busy.exclude(state="CLOSED").values_list("batch_operation__work_batch", flat=True)
        }
        for o, row in s.rows[t].items():
            if any(o in s.rows[n] and s.rows[n][o].line_id != row.line_id for n in numbers):
                refuse(
                    R7.MERGE_BATCH_NOT_FREE, field="other_batch_ids", detail="the batches stand on two lines"
                )
        s.book.merge(t, numbers, key=posting.posting_key, running=running)
        s.save(posting, Info(link_reason=why))
        target.refresh_from_db()
        for b in sources:
            b.refresh_from_db()
            record7(
                uow,
                _RES,
                "merge",
                "merged",
                b,
                {"source_work_batch_id": b.pk, "target_work_batch_id": target.pk},
                reason=why,
            )
        return target

    return once(
        caller,
        command="mergeWorkBatches",
        order_id=target.work_order_id,
        key=idempotency_key,
        content={"work_batch_id": str(target.pk), "other_batch_ids": sorted(ids(others)), "reason": why},
        may=may,
        act=act,
        again=lambda posting: WorkBatch.objects.get(pk=target.pk),
        request_id=request_id,
    )
