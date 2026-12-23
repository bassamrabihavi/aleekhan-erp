"""The three boards of the hall (07.4): lines (page 22), cutting (page 21) and the own terminal (page 23).
Every figure is counted; what waits for the SWU number is not computed at all."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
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
from .p7common import policy_in_force
from .preview import start_blockers

MAX_ROWS: Final = 500
MAX_WORK: Final = 100
MAX_LINES: Final = 50  # on the hall board
STEP: Final = 50  # batches whose figures are read together
WORKING: Final = ("PLANNED", "MATERIAL_READY", "CUTTING", "WORK_IN_PROGRESS")  # not yet at the final gate
_OVER: Final = ("MERGED", "CANCELLED", "SCRAPPED", "FG_RECEIVED")
_FULL: Final = ("work_batch__work_order__technical_package", "work_batch__serial")


@dataclass(frozen=True)
class LineRow:
    line_id: uuid.UUID
    shift_instance_id: uuid.UUID | None
    open_downtimes: int
    work_batch_id: uuid.UUID | None = None
    opc_operation_id: uuid.UUID | None = None
    ready: int = 0
    out: int = 0


type Figures = dict[uuid.UUID, OpFigures]


def _figured(
    ops: Sequence[BatchOperation], known: Figures
) -> Iterator[tuple[BatchOperation, OpFigures | None]]:
    """``ops``, which stand batch after batch, with their figures. Read for ``STEP`` batches at a time, so
    that nothing is computed for work behind the end of a list (REV-1030). ``known`` keeps what was read."""
    batches = list(dict.fromkeys(o.work_batch_id for o in ops))
    place = {b: n // STEP for n, b in enumerate(batches)}
    seen = {f.work_batch_id for f in known.values()}
    read = -1
    for o in ops:
        if place[o.work_batch_id] > read:
            read = place[o.work_batch_id]
            wanted = set(batches[read * STEP : (read + 1) * STEP]) - seen
            known |= operation_figures(wanted)
        yield o, known.get(o.pk)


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
    of_line: dict[uuid.UUID | None, list[BatchOperation]] = defaultdict(list)
    for o in ops:
        of_line[o.line_id].append(o)
    known: Figures = {}
    rows: list[LineRow] = []
    for line in lines:
        head = (line.pk, shifts.get(line.pk), stops[line.pk])
        before = len(rows)
        for o, f in _figured(of_line[line.pk], known):
            if f and (o.state == "IN_PROGRESS" or f.ready > 0):
                rows.append(LineRow(*head, o.work_batch_id, o.opc_operation_id, f.ready, f.out))
                if len(rows) > MAX_ROWS:
                    break
        if len(rows) == before:
            rows.append(LineRow(*head))
        if len(rows) > MAX_ROWS:
            break
    return rows[:MAX_ROWS], len(rows) > MAX_ROWS


@dataclass(frozen=True)
class PublicLine:
    """What the hall may read of a line. No person, serial, customer, order or quantity."""

    code: str
    title_fa: str
    state: str
    alerts: tuple[str, ...]


def public_board(lines: Sequence[LineInstance], now: dt.datetime) -> tuple[list[PublicLine], str | None]:
    """DEC-121 (a), PROVISIONAL. A stop naming only the line itself stops it; that of a station, an activity
    or a machine of a running line is an alert. The second value: the title of the running shift, if all lines
    that work have the same one. The percent waits for the SWU number and is not computed, not even hidden."""
    policy_in_force().require("DEC-121")
    ids = [x.pk for x in lines]
    running = ShiftInstance.objects.filter(line_id__in=ids, planned_start_at__lte=now, planned_end_at__gt=now)
    shifts = dict(running.exclude(status="WITHDRAWN").values_list("line_id", "shift__title_fa"))
    stops: dict[uuid.UUID, list[ProductionDowntime]] = defaultdict(list)
    for d in ProductionDowntime.objects.filter(line_id__in=ids, status="OPEN", started_at__lte=now):
        stops[d.line_id].append(d)
    held = set(
        BatchOperation.objects.filter(line_id__in=ids, work_batch__status="HOLD").values_list(
            "line_id", flat=True
        )
    )

    def of(line: LineInstance) -> PublicLine:
        mine = stops[line.pk]
        whole = any((d.station_id, d.activity_id, d.machine_downtime_id) == (None, None, None) for d in mine)
        state = "NO_SHIFT" if line.pk not in shifts else "STOPPED" if whole else "RUNNING"
        alerts = {
            "STOP_OPEN": bool(mine),
            "MACHINE_DOWN": any(d.machine_downtime_id is not None for d in mine),
            "BATCH_ON_QUALITY_HOLD": line.pk in held,
        }
        return PublicLine(line.code, line.title_fa, state, tuple(a for a, on in alerts.items() if on))

    titles = set(shifts.values())
    return [of(x) for x in lines], titles.pop() if len(titles) == 1 else None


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
        .select_related(*_FULL, "opc_operation")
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
    known = BatchOperation.objects.select_related(*_FULL, "opc_operation")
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
    figures: Figures = {}
    chosen: list[BatchOperation] = []
    for o, ready in _figured(ops, figures):
        if o.pk in running or (o.state == "OPEN" if ready is None else ready.ready > 0):
            chosen.append(o)
            if len(chosen) > MAX_WORK:
                break
    shown = chosen[:MAX_WORK]
    blockers = start_blockers(caller, shown, figures)

    def item(o: BatchOperation) -> WorkItem:
        f: OpFigures | None = figures.get(o.pk)
        done, left = (0, 0) if f is None else (f.out, f.ceiling - f.intake)
        return WorkItem(o, done, left, running.get(o.pk), blockers[o.pk])

    return [item(o) for o in shown], len(chosen) > MAX_WORK
