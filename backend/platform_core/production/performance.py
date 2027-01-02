"""What one person did on a shift of a line (07.4, DEC-120 (c) APPROVED 2026-12-23).

Seen by the person himself, the supervisor of the line, the production manager and management; the grants of
the matrix say so, this module only applies them. No ranking, no total over operations, no export and no link
to pay: the rows stand in the order of the names, never of a figure. How long the figures are kept is not
decided; nothing is deleted here.

* A row is one person and one operation of the route. The counts are those of the work he took part in and are
  not divided: ``group_work`` says that others took part, so the counts of a group are not added up either.
* ``good`` is what was recorded as good, ``rework`` what this work sent to rework; good units that this work
  spoils later count as scrap too. What Quality decides afterwards stands on the batch, not on a person.
* Counts and minutes belong to the shift whose planned window holds them, on the line of the operation, as for
  a reversal (discovery 7.3.2). A reversed entry does not count, whenever it was reversed.
* Minutes are those of the clock: two works at once on the same operation count each minute once (REV-1018).
* ``excluded``: minutes of his work during a stop outside the control of the operator, each minute once. The
  minutes of a stopped machine are read from Maintenance (P07-INV-12), for a late stop only while that machine
  stood in the time of the stop.
* Of the six reasons of a line stop (F-3) all are outside his control except a quality problem, whose minutes
  stay in his own figures (DEC-165, employer 2026-12-30 13:48:34 UTC; seeded by 0702).
* ``undecided``: the same for stops whose reason has no answer yet to "outside the control of the operator?".
  They are neither excluded nor held against him; whoever reads the row sees them. No seeded reason of a
  line stop is one.
* While somebody pauses, his time does not run and the pause stands in no figure. Whether it should was not
  asked when the five reasons of a pause were decided (employer 2027-01-02), so their answer is NULL.
* What a person earned needs the SWU number and is not computed.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from django.db.models import Q

from platform_core.authz.policy import Caller, RecordScope
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound

from .models import (
    STOP_UNDONE,
    ActivityParticipant,
    PassKind,
    ProductionDowntime,
    QuantityLedgerEntry,
    ShiftInstance,
)
from .p7common import covers, line_scope, policy_in_force, uuid7

READ: Final = "production.performance.read"
MAX_ROWS: Final = 500  # contract
_COUNTED: Final = ("OUTPUT", "SCRAP", "REWORK_OPEN")  # what the work itself gave, not what Quality decided

type Span = tuple[dt.datetime, dt.datetime]


@dataclass(frozen=True)
class PersonRow:
    member_id: uuid.UUID
    display_label: str
    opc_operation_id: uuid.UUID
    operation_title_fa: str
    good: int
    scrap: int
    rework: int
    worked_min: Decimal
    rework_min: Decimal  # part of worked_min
    excluded_min: Decimal
    undecided_min: Decimal
    group_work: bool


def _cut(start: dt.datetime, end: dt.datetime | None, window: Span) -> Span | None:
    a, b = max(start, window[0]), min(end or window[1], window[1])
    return (a, b) if a < b else None


def union(spans: Iterable[Span]) -> list[Span]:
    """Without overlaps, in the order of time."""
    out: list[Span] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def seconds(spans: Iterable[Span]) -> Decimal:
    total = sum((b - a for a, b in spans), dt.timedelta())
    return Decimal(total // dt.timedelta(microseconds=1)) / 1_000_000


def _minutes(total: Decimal) -> Decimal:
    return round(total / 60, 4)


@dataclass(frozen=True)
class _Stop:
    span: Span
    station_id: uuid.UUID | None
    activity_id: uuid.UUID | None
    machine_id: uuid.UUID | None
    outside: bool | None  # None: not decided

    def holds(self, p: ActivityParticipant) -> bool:
        """The narrowest thing the stop names; a stop that names only the line holds everybody on it."""
        work = p.activity
        if self.activity_id is not None:
            return bool(self.activity_id == work.pk)
        if self.machine_id is not None:
            return bool(self.machine_id == work.machine_id)
        return self.station_id is None or self.station_id == work.station_id


def counts_for_people(d: ProductionDowntime) -> bool:
    """False when the stop of the machine it names gives it no minutes (REV-2103): that one was cancelled, or
    a late stop no longer lies in its time. A late stop names a machine that stood in its own time (REV-1217);
    Maintenance may release that machine afterwards with an earlier time: then the stop gives no minutes, else
    another day would change. A stop that is itself cancelled or voided counts for nobody: its status says
    so."""
    stop = d.machine_downtime
    if stop is None:
        return True
    if stop.status == "CANCELLED":
        return False
    if not d.late_reason:
        return True
    begins = d.ended_at is None or stop.start_at < d.ended_at
    return begins and (stop.actual_recovery_at is None or stop.actual_recovery_at > d.started_at)


def _stops(line_id: uuid.UUID, window: Span) -> list[_Stop]:
    rows = (
        ProductionDowntime.objects.filter(line_id=line_id)
        .exclude(reason_code__outside_operator_control=False)
        .exclude(status__in=STOP_UNDONE)
        .select_related("machine_downtime", "reason_code")
    )
    out = []
    for d in rows.filter(
        Q(
            Q(machine_downtime__actual_recovery_at__isnull=True)
            | Q(machine_downtime__actual_recovery_at__gt=window[0]),
            machine_downtime__start_at__lt=window[1],
        )
        | Q(
            Q(ended_at__isnull=True) | Q(ended_at__gt=window[0]),
            machine_downtime__isnull=True,
            started_at__lt=window[1],
        )
    ):
        stop = d.machine_downtime
        if stop is None:
            span = _cut(d.started_at, d.ended_at, window)
        elif not counts_for_people(d):
            continue
        else:
            span = _cut(stop.start_at, stop.actual_recovery_at, window)
        if span is not None:
            outside = d.reason_code.outside_operator_control
            out.append(_Stop(span, d.station_id, d.activity_id, stop and stop.machine_id, outside))
    return out


def _of_whom(caller: Caller, shift: ShiftInstance) -> Q:
    """Everybody on the line, or only the caller himself (grant "own"); 403 / 404 otherwise."""
    may = covers(caller, READ)
    if may(line_scope(shift.line_id)):
        return Q()
    if may(RecordScope(owners=frozenset([caller.user_id]))):
        return Q(member__user_id=caller.user_id)
    raise NotFound()


def shift_performance(caller: Caller, shift_instance_id: Any) -> tuple[ShiftInstance, list[PersonRow]]:
    covers(caller, READ)  # 403 before 404
    policy_in_force().require("DEC-120")
    shift = ShiftInstance.objects.filter(pk=uuid7(shift_instance_id, field="shift_instance_id")).first()
    if shift is None:
        raise NotFound()
    whom = _of_whom(caller, shift)
    window = (shift.planned_start_at, min(shift.planned_end_at, db_now()))
    stretches: list[ActivityParticipant] = []
    if shift.status != "WITHDRAWN" and window[0] < window[1]:
        stretches = list(
            ActivityParticipant.objects.filter(
                whom,
                Q(to_at__isnull=True) | Q(to_at__gt=window[0]),
                activity__batch_operation__line_id=shift.line_id,
                from_at__lt=window[1],
            ).select_related("member", "activity__batch_operation__opc_operation")
        )
    if whom and not stretches:
        raise NotFound()  # he took no part: the shift is not his
    return shift, _rows(shift, window, stretches)


type _Key = tuple[uuid.UUID, uuid.UUID]


def _rows(shift: ShiftInstance, window: Span, stretches: list[ActivityParticipant]) -> list[PersonRow]:
    work = {p.activity_id for p in stretches}
    reversed_ = QuantityLedgerEntry.objects.filter(reverses_entry__activity_id__in=work)
    entries = QuantityLedgerEntry.objects.filter(
        activity_id__in=work,
        kind__in=_COUNTED,
        occurred_at__gte=shift.planned_start_at,
        occurred_at__lt=shift.planned_end_at,
    ).exclude(pk__in=reversed_.values("reverses_entry_id"))
    counted: Counter[tuple[uuid.UUID, str]] = Counter()
    for activity, kind, qty in entries.values_list("activity_id", "kind", "qty"):
        counted[activity, kind] += qty
    people: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    everybody = ActivityParticipant.objects.filter(activity_id__in=work)
    for activity, member in everybody.values_list("activity_id", "member_id"):
        people[activity].add(member)
    stops = _stops(shift.line_id, window) if stretches else []

    of: dict[_Key, list[ActivityParticipant]] = defaultdict(list)
    for p in stretches:
        of[p.member_id, p.activity.batch_operation.opc_operation_id].append(p)
    out = []
    for (member, operation), mine in of.items():
        worked: list[Span] = []
        rework: list[Span] = []
        excluded: list[Span] = []
        undecided: list[Span] = []
        for p in mine:
            span = _cut(p.from_at, p.to_at, window)
            if span is None:
                continue
            worked.append(span)
            if p.activity.pass_kind == PassKind.REWORK:
                rework.append(span)
            for x in stops:
                if x.holds(p) and (c := _cut(*x.span, span)):
                    (excluded if x.outside else undecided).append(c)
        own = {p.activity_id for p in mine}
        good, scrap, faulty = (sum(counted[a, kind] for a in own) for kind in _COUNTED)
        out.append(
            PersonRow(
                member_id=member,
                display_label=mine[0].member.display_label,
                opc_operation_id=operation,
                operation_title_fa=mine[0].activity.batch_operation.opc_operation.title_fa,
                good=good,
                scrap=scrap,
                rework=faulty,
                worked_min=_minutes(seconds(union(worked))),
                rework_min=_minutes(seconds(union(rework))),
                excluded_min=_minutes(seconds(union(excluded))),
                # a minute that is excluded anyway is not open
                undecided_min=_minutes(seconds(union(excluded + undecided)) - seconds(union(excluded))),
                group_work=any(len(people[a]) > 1 for a in own),
            )
        )
    place = {
        p.activity.batch_operation.opc_operation_id: p.activity.batch_operation.route_position
        for p in stretches
    }
    return sorted(
        out, key=lambda r: (r.display_label, r.member_id, place[r.opc_operation_id], r.opc_operation_id)
    )
