"""Read models of PHASE_05 / 05.4 (no write): run impact (page 31 / 33), bottlenecks and the page-3 control
tower. Ids, codes, counts and minutes only - never a person's label, a customer or a free text.

* :func:`bottlenecks` of a run: per resource the minutes allocated by the run (``load_minutes``) against the
  minutes of its windows in the run's input snapshot (``available_minutes``; a machine counts every approved
  slot); highest load share first. A resource with allocations but no window in the snapshot has
  ``available_minutes`` NULL (unknown), never 0.
* :func:`run_impact`: current commitments the run would move (committed date vs. the run's last operation end,
  local date Asia/Tehran), serials of the run without a current commitment, the donor / receiver effects of
  the transfers computed by the run, the bottlenecks and the age of the run's input snapshot.
* :func:`control_tower`: counts of current commitments, line load of the COMMITTED schedule against the
  APPROVED-calendar capacity of the same window (``capacity.compute_available``; unknown days stay unknown),
  the bottlenecks of the committed run, pending decisions (oldest first) and the sections owned by later
  phases (``unavailable`` - never a number).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any, Final

from django.db import connection
from django.db.models import Count, Sum

from platform_core.engine.context import db_now
from platform_core.engineering.models import RevisionStatus
from platform_core.resources.models import CalendarRevision, LineInstance, LineStatus
from platform_core.workforce.models import SkillStatus, SkillValidity

from . import calendar_windows as cw
from .capacity import MAX_SPAN_DAYS, compute_available
from .models import (
    COMMITTABLE,
    Commitment,
    CommitmentStatus,
    CommittedAllocation,
    FastTrackRequest,
    FastTrackStatus,
    Firmness,
    ResourceAllocation,
    ResourceTransfer,
    RunApproval,
    RunState,
    ScenarioRun,
    ScheduleStatus,
    ScheduleVersion,
    TransferStatus,
)

UNAVAILABLE: Final = (
    {"section": "material_shortage", "phase": "PHASE_06", "decision_id": "DEC-015"},
    {"section": "wip_progress", "phase": "PHASE_07", "decision_id": None},
    {"section": "swu", "phase": "PHASE_07", "decision_id": "DEC-012"},
)
MAX_LINES: Final = 50


def _minutes(a: dt.datetime, b: dt.datetime) -> Decimal:
    return Decimal(int((b - a).total_seconds() // 60))


def _window_total(per_line: dict[str, list[list[int]]]) -> int:
    merged: list[tuple[int, int]] = []
    for a, b in sorted((int(w[0]), int(w[1])) for ws in per_line.values() for w in ws):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return sum(b - a for a, b in merged)


def bottlenecks(r: ScenarioRun, *, limit: int = 50) -> list[dict[str, Any]]:
    snap: dict[str, Any] = r.input_snapshot or {}
    available: dict[tuple[str, str], int] = {}
    for p in snap.get("persons", []):
        available[("PERSON", str(p["id"]))] = _window_total(p.get("windows") or {})
    for m in snap.get("machines", []):
        available[("MACHINE", str(m["id"]))] = _window_total(m.get("windows") or {}) * int(
            m.get("slots") or 1
        )
    load: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for kind, rid, a, b in ResourceAllocation.objects.filter(
        run=r, resource_kind__in=("PERSON", "MACHINE")
    ).values_list("resource_kind", "resource_id", "start_at", "end_at"):
        load[(kind, str(rid))] += _minutes(a, b)
    rows = []
    for key, minutes in load.items():
        avail = available.get(key)
        share = minutes / Decimal(avail) if avail else Decimal("Infinity")
        rows.append((share, key, minutes, avail))
    rows.sort(key=lambda x: (-x[0], x[1]))
    return [
        {
            "resource_kind": key[0],
            "resource_id": key[1],
            "load_minutes": str(minutes),
            "available_minutes": str(avail) if avail is not None else None,
        }
        for _share, key, minutes, avail in rows[:limit]
    ]


def transfer_effect(raw: dict[str, Any] | None, *, net: bool = False) -> dict[str, Any] | None:
    """The stored donor / receiver / net effect (``runs._transfer_effects``) in the contract shape."""
    if raw is None:
        return None

    def num(key: str) -> str | None:
        return str(raw[key]) if raw.get(key) is not None else None

    def count(key: str) -> int | None:
        return int(raw[key]) if raw.get(key) is not None else None

    return {
        "line_id": None if net else raw.get("line_id"),
        "capacity_person_min_delta": num("capacity_person_minutes"),
        "capacity_machine_slot_min_delta": num("capacity_machine_slot_minutes"),
        "planned_person_min": None if net else num("planned_person_minutes"),
        "planned_serials": None if net else count("planned_serials"),
        "late_serials": count("late_serials_total" if net else "late_serials"),
        "unscheduled_serials": count("unscheduled_serials_total") if net else None,
    }


def run_impact(r: ScenarioRun) -> dict[str, Any]:
    snap: dict[str, Any] = r.input_snapshot or {}
    ends: dict[str, dt.datetime] = {}
    for serial, end in ResourceAllocation.objects.filter(run=r).values_list("serial_id", "end_at"):
        key = str(serial)
        ends[key] = max(ends.get(key, end), end)
    planned = {sid: cw.local_day(e - dt.timedelta(microseconds=1)) for sid, e in ends.items()}
    rows = []
    seen: set[str] = set()
    for c in Commitment.objects.exclude(status=CommitmentStatus.SUPERSEDED).order_by("serial_id"):
        sid = str(c.serial_id)
        seen.add(sid)
        new = planned.get(sid)
        rows.append(
            {
                "serial_id": sid,
                "current_commitment_id": str(c.pk),
                "current_date": c.committed_date.isoformat(),
                "scenario_date": new.isoformat() if new else None,
                "delta_days": (new - c.committed_date).days if new else None,
            }
        )
    for sid in sorted(set(planned) - seen):
        rows.append(
            {
                "serial_id": sid,
                "current_commitment_id": None,
                "current_date": None,
                "scenario_date": planned[sid].isoformat(),
                "delta_days": None,
            }
        )
    lines = []
    for t in ResourceTransfer.objects.filter(computed_by_run=r).exclude(status=TransferStatus.REMOVED):
        for raw in (t.donor_effect, t.receiver_effect):
            eff = transfer_effect(raw)
            if eff is not None:
                lines.append(eff)
    as_of = snap.get("as_of")
    age = 0
    if as_of:
        age = max(0, int((db_now() - dt.datetime.fromisoformat(as_of)).total_seconds()))
    return {
        "run_id": str(r.pk),
        "base_schedule_version_id": snap.get("base_schedule_version_id"),
        "commitments": rows[:1000],
        "lines": lines[:50],
        "bottlenecks": bottlenecks(r),
        "input_age_seconds": age,
    }


# ------------------------------------------------------------------------------------------- control tower
def _released_serials() -> int:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(DISTINCT serial_id) FROM public.planning_demand_v WHERE serial_id IS NOT NULL"
        )
        row = cur.fetchone()
    return int(row[0]) if row else 0


def _sum_days(rows: list[dict[str, Any]]) -> Decimal | None:
    """Sum of the known days; None when no day is known (unknown is never 0)."""
    known = [Decimal(d["minutes"]) for r in rows for d in r["days"] if d["minutes"] is not None]
    return sum(known, Decimal(0)) if known else None


def _line_load(v: ScheduleVersion, limit: int = MAX_LINES) -> tuple[list[dict[str, Any]], bool]:
    """The first ``limit`` active lines by code, and whether there are more."""
    first = cw.local_day(max(v.horizon_from, db_now()))
    last = min(
        cw.local_day(v.horizon_to - dt.timedelta(microseconds=1)),
        first + dt.timedelta(days=MAX_SPAN_DAYS - 1),
    )
    if last < first:
        return [], False
    lo = dt.datetime.combine(first, dt.time(0), tzinfo=cw.TEHRAN)
    hi = dt.datetime.combine(last + dt.timedelta(days=1), dt.time(0), tzinfo=cw.TEHRAN)
    demand = {
        (str(row["line_id"]), row["resource_kind"]): (row["pm"], row["mm"])
        for row in CommittedAllocation.objects.filter(
            schedule_version=v, start_at__lt=hi, end_at__gt=lo, line__isnull=False
        )
        .values("line_id", "resource_kind")
        .annotate(pm=Sum("person_min"), mm=Sum("machine_min"))
    }
    cap = compute_available(first_day=first, last_day=last)
    out = []
    lines = list(LineInstance.objects.filter(status=LineStatus.ACTIVE).order_by("code")[: limit + 1])
    for ln in lines[:limit]:
        lid = str(ln.pk)
        persons = [p for p in cap["persons"] if p["line_id"] == lid]
        machines = [m for m in cap["machines"] if m["line_id"] == lid]
        machine_avail = None
        for m in machines:
            total = _sum_days([m])
            if total is not None:
                machine_avail = (machine_avail or Decimal(0)) + total * int(m["slots"])
        pm = demand.get((lid, "PERSON"), (None, None))[0]
        mm = demand.get((lid, "MACHINE"), (None, None))[1]
        avail_p = _sum_days(persons)
        out.append(
            {
                "line_id": lid,
                "demand_person_min": str(pm) if pm is not None else "0",
                "available_person_min": str(avail_p) if avail_p is not None else None,
                "demand_machine_min": str(mm) if mm is not None else "0",
                "available_machine_min": str(machine_avail) if machine_avail is not None else None,
            }
        )
    return out, len(lines) > limit


def _pending() -> list[dict[str, Any]]:
    items: list[tuple[dt.datetime, str, uuid.UUID]] = []
    items += [
        (f.created_at, "FAST_TRACK", f.pk)
        for f in FastTrackRequest.objects.filter(status=FastTrackStatus.REQUESTED).order_by("created_at")[:50]
    ]
    items += [
        (t.created_at, "RESOURCE_TRANSFER", t.pk)
        for t in ResourceTransfer.objects.filter(status=TransferStatus.PROPOSED).order_by("created_at")[:50]
    ]
    items += [
        (r.finished_at or r.queued_at, "SCENARIO_APPROVAL", r.pk)
        for r in ScenarioRun.objects.filter(
            state=RunState.SUCCEEDED,
            approval_status=RunApproval.NONE,
            scenario_kind__in=COMMITTABLE,
            solver_status__in=("OPTIMAL", "FEASIBLE"),
        ).order_by("finished_at")[:50]
    ]
    items += [
        (c.submitted_at or c.created_at, "CALENDAR_APPROVAL", c.pk)
        for c in CalendarRevision.objects.filter(status=RevisionStatus.SUBMITTED).order_by("submitted_at")[
            :50
        ]
    ]
    items += [
        (s.created_at, "SKILL_APPROVAL", s.pk)
        for s in SkillValidity.objects.filter(status=SkillStatus.PROPOSED).order_by("created_at")[:50]
    ]
    items.sort(key=lambda x: (x[0], str(x[2])))
    return [{"kind": k, "ref_id": str(pk), "since": since} for since, k, pk in items[:50]]


def control_tower(*, max_lines: int | None = None) -> dict[str, Any]:
    """``max_lines``: for the assistant, which also has to say when the list of lines was cut (``truncated``).
    The page of PHASE_05 reads without it and keeps its contract."""
    v = ScheduleVersion.objects.filter(status=ScheduleStatus.COMMITTED).first()
    current = Commitment.objects.exclude(status=CommitmentStatus.SUPERSEDED)
    by_status = {row["status"]: row["n"] for row in current.values("status").annotate(n=Count("id"))}
    tentative = current.filter(firmness=Firmness.TENTATIVE).count()
    load, more = _line_load(v, max_lines or MAX_LINES) if v else ([], False)
    return {
        **({} if max_lines is None else {"truncated": more}),
        "as_of": db_now(),
        "schedule_version_id": str(v.pk) if v else None,
        "active_serial_count": _released_serials(),
        "commitment_counts": {
            "on_track": int(by_status.get(CommitmentStatus.ON_TRACK, 0)),
            "at_risk": int(by_status.get(CommitmentStatus.AT_RISK, 0)),
            "late": int(by_status.get(CommitmentStatus.LATE, 0)),
            "tentative": tentative,
        },
        "line_load": load,
        "bottlenecks": bottlenecks(ScenarioRun.objects.get(pk=v.source_run_id), limit=20) if v else [],
        "decisions_pending": _pending(),
        "unavailable": [dict(x) for x in UNAVAILABLE],
    }


__all__ = ["UNAVAILABLE", "bottlenecks", "control_tower", "run_impact", "transfer_effect"]
