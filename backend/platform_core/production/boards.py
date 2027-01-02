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
from .handed import counted
from .models import (
    ActivityParticipant,
    BatchOperation,
    ProductionDowntime,
    QuantityLedgerEntry,
    ShiftInstance,
    WorkBatch,
)
from .ownline import lines_of, refused_lines
from .p7common import policy_in_force
from .policy import CorrectedBy
from .preview import previews
from .shiftread import shift_of, turn_of

MAX_ROWS: Final = 500
MAX_WORK: Final = 100
MAX_ENTRIES: Final = 100  # the latest own entries on the terminal
MAX_LINES: Final = 50  # on the hall board
STEP: Final = 50  # batches whose figures are read together
WORKING: Final = ("PLANNED", "MATERIAL_READY", "CUTTING", "WORK_IN_PROGRESS")  # not yet at the final gate
_OVER: Final = ("MERGED", "CANCELLED", "SCRAPPED", "FG_RECEIVED")
_FULL: Final = ("work_batch__work_order__technical_package", "work_batch__serial")


@dataclass(frozen=True)
class LineRow:
    line: LineInstance
    shift_instance_id: uuid.UUID | None
    open_downtimes: int
    operation: BatchOperation | None = None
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
        .select_related("work_batch__serial", "opc_operation")
        .order_by("work_batch__created_at", "work_batch_id", "route_position")
    )
    of_line: dict[uuid.UUID | None, list[BatchOperation]] = defaultdict(list)
    for o in ops:
        of_line[o.line_id].append(o)
    known: Figures = {}
    rows: list[LineRow] = []
    for line in lines:
        head = (line, shifts.get(line.pk), stops[line.pk])
        before = len(rows)
        for o, f in _figured(of_line[line.pk], known):
            if f and (o.state == "IN_PROGRESS" or f.ready > 0):
                rows.append(LineRow(*head, o, f.ready, f.out))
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


@dataclass(frozen=True)
class PublicShift:
    """The running shift, when all lines that work have the same one."""

    title_fa: str | None = None
    start_at: dt.datetime | None = None
    end_at: dt.datetime | None = None


def public_board(lines: Sequence[LineInstance], now: dt.datetime) -> tuple[list[PublicLine], PublicShift]:
    """DEC-121 (a), APPROVED 2026-12-24. A stop naming only the line itself stops it; that of a station, an
    activity or a machine of a running line is an alert. The second value: the running shift; its times are
    given only if they too are the same everywhere. The percent waits for the SWU number and is not computed,
    not even hidden."""
    policy_in_force().require("DEC-121")
    ids = [x.pk for x in lines]
    running = ShiftInstance.objects.filter(line_id__in=ids, planned_start_at__lte=now, planned_end_at__gt=now)
    shifts = {
        line: (title, start, end)
        for line, title, start, end in running.exclude(status="WITHDRAWN").values_list(
            "line_id", "shift__title_fa", "planned_start_at", "planned_end_at"
        )
    }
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

    titles, times = {t for t, _, _ in shifts.values()}, {(a, b) for _, a, b in shifts.values()}
    title = titles.pop() if len(titles) == 1 else None
    start, end = times.pop() if title is not None and len(times) == 1 else (None, None)
    return [of(x) for x in lines], PublicShift(title, start, end)


@dataclass(frozen=True)
class CuttingRow:
    batch: WorkBatch
    complete_sets: int
    transferred: int
    limiting_bom_node_id: uuid.UUID | None
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]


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
    before = previews(caller, ops, figures)
    named = {o.pk: o.opc_operation.bom_node_id for o in ops}
    sent = Counter[uuid.UUID]()
    for batch, n in counted(ids).values_list("work_batch_id", "sets"):
        sent[batch] += n
    out = []
    for b in batches:
        sets, scarce = complete_sets(parts.get(b.pk, ()))
        mine = [before[o.pk] for o in ops if o.work_batch_id == b.pk]
        why = tuple(dict.fromkeys(r for p in mine for r in p.blockers))
        but = tuple(dict.fromkeys(r for p in mine for r in p.warnings))
        out.append(CuttingRow(b, sets, sent[b.pk], named.get(scarce) if scarce else None, why, but))
    return out


@dataclass(frozen=True)
class WorkItem:
    operation: BatchOperation
    done: int
    remaining: int
    running_activity_id: uuid.UUID | None
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]


def my_work(caller: Caller) -> tuple[list[WorkItem], bool]:
    """Own work that is not ended, then what stands ready on the lines of the caller. Only facts of the
    pieces: nothing about another person. A caller who is in no list of people has no work here. ``blockers``
    begins with the rule of the own line: help on another line is resumed by the supervisor there."""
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
    own = lines_of(me)
    if own:
        ops += list(
            known.filter(line_id__in=own, state__in=("OPEN", "IN_PROGRESS"), is_quality_gate=False)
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
    before = previews(caller, shown, figures)
    refused = refused_lines(caller, {o.line_id for o in shown})

    def item(o: BatchOperation) -> WorkItem:
        f: OpFigures | None = figures.get(o.pk)
        done, left = (0, 0) if f is None else (f.out, f.ceiling - f.intake)
        no = [] if o.line_id not in refused else [str(refused[o.line_id])]
        return WorkItem(
            o, done, left, running.get(o.pk), (*no, *before[o.pk].blockers), before[o.pk].warnings
        )

    return [item(o) for o in shown], len(chosen) > MAX_WORK


# what a person records on the terminal; Quality and the reversals stand elsewhere
_RECORDED: Final = ("OUTPUT", "SCRAP", "REWORK_OPEN")


@dataclass(frozen=True)
class OwnEntry:
    entry: QuantityLedgerEntry
    reversed: bool


@dataclass(frozen=True)
class OwnDay:
    """What the terminal says of the caller's line and of his own entries (07.5)."""

    line: LineInstance | None = None
    shift: ShiftInstance | None = None
    entries: tuple[OwnEntry, ...] = ()
    truncated: bool = False
    corrected_by: CorrectedBy = CorrectedBy.PRODUCTION_MANAGER


def my_day(caller: Caller, now: dt.datetime) -> OwnDay:
    """The home line (without one, the line he is assigned to), its shift that runs now, and what the caller
    himself recorded in that shift, the latest first. An operator reads neither the shifts nor the ledger, so
    this is where he finds the shift of his own figures and the entry he may correct (DEC-117 (a)). Without a
    running shift there are no entries: whose turn a correction is then is no longer his."""
    me = WorkforceMember.objects.filter(user_id=caller.user_id, status="ACTIVE")
    member = me.first()
    lines = [] if member is None else lines_of(member)
    if not lines:
        return OwnDay()
    line = LineInstance.objects.get(pk=lines[0])
    shift = shift_of(line.pk, now)
    if shift is None:
        return OwnDay(line)
    rows = QuantityLedgerEntry.objects.filter(
        recorded_by_id=caller.user_id,
        kind__in=_RECORDED,
        batch_operation__line_id=line.pk,
        occurred_at__gte=shift.planned_start_at,
        occurred_at__lt=shift.planned_end_at,
    ).select_related("batch_operation__opc_operation", "work_batch__serial")
    found = list(rows.order_by("-occurred_at", "-pk")[: MAX_ENTRIES + 1])
    back = set(
        QuantityLedgerEntry.objects.filter(reverses_entry__in=found).values_list(
            "reverses_entry_id", flat=True
        )
    )
    shown = tuple(OwnEntry(e, e.pk in back) for e in found[:MAX_ENTRIES])
    return OwnDay(line, shift, shown, len(found) > MAX_ENTRIES, turn_of(shift, now))
