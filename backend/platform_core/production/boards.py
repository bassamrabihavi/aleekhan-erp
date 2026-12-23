"""The three boards of the hall (07.4): lines (page 22), cutting (page 21) and the own terminal (page 23).
Every figure is counted; what waits for the SWU number is not computed at all."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from platform_core.authz.policy import Caller
from platform_core.resources.models import LineInstance
from platform_core.workforce.models import WorkforceMember

from .figures import OpFigures, by_batch, complete_sets, operation_figures
from .models import (
    ActivityParticipant,
    BatchOperation,
    BatchTransfer,
    ProductionDowntime,
    ShiftInstance,
    WorkBatch,
)
from .preview import start_blockers

MAX_ROWS: Final = 500
MAX_WORK: Final = 100
WORKING: Final = ("PLANNED", "MATERIAL_READY", "CUTTING", "WORK_IN_PROGRESS")  # not yet at the final gate
_OVER: Final = ("MERGED", "CANCELLED", "SCRAPPED", "FG_RECEIVED")
_FULL: Final = "work_batch__work_order__technical_package"


@dataclass(frozen=True)
class LineRow:
    line_id: uuid.UUID
    shift_instance_id: uuid.UUID | None
    open_downtimes: int
    work_batch_id: uuid.UUID | None = None
    opc_operation_id: uuid.UUID | None = None
    ready: int = 0
    out: int = 0


def line_board(lines: Sequence[LineInstance], now: dt.datetime) -> tuple[list[LineRow], bool]:
    """A row for every operation of a line where units stand or work was begun, and one row for a line without
    any. The second value: there is more than ``MAX_ROWS``."""
    ids = [x.pk for x in lines]
    running = ShiftInstance.objects.filter(line_id__in=ids, planned_start_at__lte=now, planned_end_at__gt=now)
    running = running.exclude(status="WITHDRAWN")
    shifts = dict(running.order_by("planned_start_at", "pk").values_list("line_id", "pk"))
    stops = Counter(
        ProductionDowntime.objects.filter(line_id__in=ids, status="OPEN").values_list("line_id", flat=True)
    )
    ops = list(
        BatchOperation.objects.filter(line_id__in=ids, state__in=("OPEN", "IN_PROGRESS"))
        .exclude(work_batch__status__in=_OVER)
        .exclude(work_batch__work_order__status__in=("CLOSED", "CANCELLED"))
        .order_by("work_batch__created_at", "work_batch_id", "route_position")
    )
    figures = operation_figures({o.work_batch_id for o in ops})
    rows = []
    for line in lines:
        head = (line.pk, shifts.get(line.pk), stops[line.pk])
        mine = [o for o in ops if o.line_id == line.pk]
        busy = [
            LineRow(*head, o.work_batch_id, o.opc_operation_id, f.ready, f.out)
            for o in mine
            if (f := figures.get(o.pk)) and (o.state == "IN_PROGRESS" or f.ready > 0)
        ]
        rows += busy or [LineRow(*head)]
    return rows[:MAX_ROWS], len(rows) > MAX_ROWS


@dataclass(frozen=True)
class CuttingRow:
    batch: WorkBatch
    complete_sets: int
    transferred: int
    limiting_bom_node_id: uuid.UUID | None
    blockers: tuple[str, ...]


def cutting_rows(caller: Caller, batches: Sequence[WorkBatch]) -> list[CuttingRow]:
    ids = [b.pk for b in batches]
    figures = operation_figures(ids)
    parts = by_batch(figures)
    first = [f.batch_operation_id for f in figures.values() if f.first]
    ops = list(
        BatchOperation.objects.filter(pk__in=first)
        .select_related(_FULL, "opc_operation")
        .order_by("route_position")
    )
    blockers = start_blockers(caller, ops, figures)
    named = {o.pk: o.opc_operation.bom_node_id for o in ops}
    sent = Counter[uuid.UUID]()
    accepted = BatchTransfer.objects.filter(work_batch_id__in=ids, status="ACCEPTED")
    for batch, n in accepted.values_list("work_batch_id", "received_qty"):
        sent[batch] += n or 0
    out = []
    for b in batches:
        sets, scarce = complete_sets(parts.get(b.pk, ()))
        why = dict.fromkeys(r for o in ops if o.work_batch_id == b.pk for r in blockers[o.pk])
        out.append(CuttingRow(b, sets, sent[b.pk], named.get(scarce) if scarce else None, tuple(why)))
    return out


@dataclass(frozen=True)
class WorkItem:
    operation: BatchOperation
    done: int
    remaining: int
    running_activity_id: uuid.UUID | None
    blockers: tuple[str, ...]


def my_work(caller: Caller) -> tuple[list[WorkItem], bool]:
    """Own work that is not ended, then what stands ready on the line of the caller. Only facts of the pieces:
    nothing about another person. A caller who is in no list of people has no work here."""
    me = WorkforceMember.objects.filter(user_id=caller.user_id, status="ACTIVE").first()
    if me is None:
        return [], False
    mine = ActivityParticipant.objects.filter(member=me, activity__state__in=("RUNNING", "PAUSED"))
    running = dict(
        mine.order_by("activity__started_at").values_list("activity__batch_operation_id", "activity_id")
    )
    known = BatchOperation.objects.select_related(_FULL, "work_batch__serial", "opc_operation")
    order = ("work_batch__created_at", "work_batch_id", "route_position")
    ops = list(known.filter(pk__in=running).order_by(*order))
    if me.home_line_id is not None:
        ops += list(
            known.filter(line_id=me.home_line_id, state__in=("OPEN", "IN_PROGRESS"), is_quality_gate=False)
            .filter(work_batch__work_order__status__in=("RELEASED", "IN_PROGRESS", "ON_HOLD"))
            .exclude(work_batch__status__in=_OVER)
            .exclude(pk__in=running)
            .order_by(*order)
        )
    figures = operation_figures({o.work_batch_id for o in ops})

    def offered(o: BatchOperation) -> bool:
        f = figures.get(o.pk)
        return o.pk in running or (o.state == "OPEN" if f is None else f.ready > 0)

    chosen = [o for o in ops if offered(o)]
    shown = chosen[:MAX_WORK]
    blockers = start_blockers(caller, shown, figures)

    def item(o: BatchOperation) -> WorkItem:
        f: OpFigures | None = figures.get(o.pk)
        done, left = (0, 0) if f is None else (f.out, f.ceiling - f.intake)
        return WorkItem(o, done, left, running.get(o.pk), blockers[o.pk])

    return [item(o) for o in shown], len(chosen) > MAX_WORK
