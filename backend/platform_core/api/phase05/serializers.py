"""PHASE_05 read models (contract 0.15.0-draft, 05.4): the engine rows as the OpenAPI schemas name them.

* Every figure comes from a stored row or an engine computation; an unknown value is ``null`` (never 0).
* Lists are serialised per page in one batch (related rows read once per page, never per row).
* Privacy (DEC-086 (a)): a roster entry is a ``display_label`` (no personnel number, national id, phone or
  salary) and is shown only by the roster endpoints (``resource.workforce.read``); every planning read
  (allocations, transfers, capacity, runs) names a person by ``member_id`` only. An absence is its interval
  and kind - never a reason or a medical detail.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models import Count

from platform_core.engineering.opc_models import OpcOperation
from platform_core.maintenance.models import Downtime, Machine
from platform_core.planning.models import (
    CapacityScenario,
    Commitment,
    ConstraintViolation,
    FastTrackRequest,
    ForecastConsumption,
    ForecastLine,
    PlanningEstimate,
    PlanningProgram,
    ProgramVersion,
    ProgramVersionStatus,
    ResourceAllocation,
    ResourceTransfer,
    ResourceTransferMachine,
    ResourceTransferMember,
    RunState,
    ScenarioOrderLine,
    ScenarioRun,
    ScheduleVersion,
)
from platform_core.planning.p5common import dec_text
from platform_core.planning.read_models import transfer_effect
from platform_core.resources.models import (
    CalendarBreak,
    CalendarException,
    CalendarRevision,
    CalendarRotationDay,
    CalendarShift,
    CalendarWeekDay,
    LineInstance,
    LineProductType,
    ResourceCalendar,
)
from platform_core.workforce.models import PlannedAbsence, ShiftAssignment, SkillValidity, WorkforceMember

from ..phase01.common import sid, utc, utc_req

FIRM_BLOCKER_FA: Final = {
    "SCENARIO_NOT_COMMITTABLE": "سناریوی WHAT_IF هرگز به تعهد قطعی تبدیل نمی‌شود.",
    "RULE_SET_NOT_APPROVED": "قواعد حل‌کننده هنوز تأیید مالک ندارد (پیش‌فرض فنی، DEC-088).",
    "CALENDAR_NOT_APPROVED": "تقویم تأییدشده برای همهٔ روزهای افق وجود ندارد.",
    "PLANNING_ESTIMATE_USED": "برآورد برنامه‌ریزی به‌جای استاندارد منتشرشده به کار رفته است.",
}


def _num(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return dec_text(value)
    if isinstance(value, float):
        return dec_text(Decimal(repr(value)))
    return str(value)


def rows_of[T](one: Callable[[T], dict[str, Any]]) -> Callable[[Sequence[T]], list[dict[str, Any]]]:
    def many(items: Sequence[T]) -> list[dict[str, Any]]:
        return [one(x) for x in items]

    return many


def check_problem(
    code: str,
    message_fa: str,
    *,
    severity: str = "BLOCKING",
    ref_kind: str | None = None,
    ref_id: str | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "ref_kind": ref_kind,
        "ref_id": ref_id,
        "message_fa": message_fa,
    }


# =============================================================================================== programs
def _current_versions(program_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    out: dict[uuid.UUID, uuid.UUID] = {}
    for pid, vid in (
        ProgramVersion.objects.filter(program_id__in=program_ids, status=ProgramVersionStatus.APPROVED)
        .order_by("program_id", "-version_no")
        .values_list("program_id", "id")
    ):
        out.setdefault(pid, vid)
    return out


def programs(items: Sequence[PlanningProgram]) -> list[dict[str, Any]]:
    current = _current_versions([p.pk for p in items])
    return [
        {
            "program_id": str(p.pk),
            "kind": p.kind,
            "code": p.code,
            "title_fa": p.title_fa,
            "parent_program_id": sid(p.parent_program_id),
            "period_start": p.period_start.isoformat(),
            "period_end": p.period_end.isoformat(),
            "current_version_id": sid(current.get(p.pk)),
            "row_version": p.row_version,
            "created_at": utc_req(p.created_at),
        }
        for p in items
    ]


def program(p: PlanningProgram) -> dict[str, Any]:
    return programs([p])[0]


def program_versions(items: Sequence[ProgramVersion]) -> list[dict[str, Any]]:
    counts = dict(
        ForecastLine.objects.filter(program_version_id__in=[v.pk for v in items])
        .values("program_version_id")
        .annotate(n=Count("id"))
        .values_list("program_version_id", "n")
    )
    return [
        {
            "program_version_id": str(v.pk),
            "program_id": str(v.program_id),
            "version_no": v.version_no,
            "status": v.status,
            "based_on_version_id": sid(v.based_on_version_id),
            "change_reason": v.change_reason or None,
            "forecast_line_count": int(counts.get(v.pk, 0)),
            "submitted_by": sid(v.submitted_by_id),
            "decided_by": sid(v.decided_by_id),
            "decided_at": utc(v.decided_at),
            "decision_reason": v.decision_reason or None,
            "row_version": v.row_version,
            "created_at": utc_req(v.created_at),
        }
        for v in items
    ]


def program_version(v: ProgramVersion) -> dict[str, Any]:
    return program_versions([v])[0]


def forecast_line(ln: ForecastLine) -> dict[str, Any]:
    return {
        "forecast_line_id": str(ln.pk),
        "program_version_id": str(ln.program_version_id),
        "customer_id": sid(ln.customer_id),
        "product_id": str(ln.product_id),
        "style_id": sid(ln.style_id),
        "quantity": dec_text(ln.quantity),
        "uom_code": ln.uom_id,
        "period_start": ln.period_start.isoformat(),
        "period_end": ln.period_end.isoformat(),
        "note": ln.note or None,
        "row_version": ln.row_version,
    }


def consumption(c: ForecastConsumption) -> dict[str, Any]:
    return {
        "consumption_id": str(c.pk),
        "program_version_id": str(c.program_version_id),
        "forecast_line_id": str(c.forecast_line_id),
        "order_line_id": str(c.order_line_id),
        "serial_id": sid(c.serial_id),
        "consumed_qty": dec_text(c.consumed_qty),
        "uom_code": c.uom_id,
        "rule_version": c.rule_version,
        "consumed_at": utc_req(c.consumed_at),
    }


# =============================================================================================== resources
def lines(items: Sequence[LineInstance]) -> list[dict[str, Any]]:
    types: dict[uuid.UUID, list[str]] = defaultdict(list)
    for lid, pt in (
        LineProductType.objects.filter(line_id__in=[x.pk for x in items])
        .order_by("product_class_id")
        .values_list("line_id", "product_class_id")
    ):
        types[lid].append(str(pt))
    return [
        {
            "line_id": str(x.pk),
            "code": x.code,
            "title_fa": x.title_fa,
            "product_type_ids": types.get(x.pk, []),
            "calendar_id": sid(x.calendar_id),
            "org_unit_id": sid(x.org_unit_id),
            "status": x.status,
            "row_version": x.row_version,
        }
        for x in items
    ]


def line(x: LineInstance) -> dict[str, Any]:
    return lines([x])[0]


def calendars(items: Sequence[ResourceCalendar]) -> list[dict[str, Any]]:
    approved: dict[uuid.UUID, uuid.UUID] = {}
    for cid, rid in (
        CalendarRevision.objects.filter(calendar_id__in=[c.pk for c in items], status="APPROVED")
        .order_by("calendar_id", "-valid_from", "-revision_no")
        .values_list("calendar_id", "id")
    ):
        approved.setdefault(cid, rid)
    return [
        {
            "calendar_id": str(c.pk),
            "code": c.code,
            "title_fa": c.title_fa,
            "scope_kind": c.scope_kind,
            "approved_revision_id": sid(approved.get(c.pk)),
            "row_version": c.row_version,
        }
        for c in items
    ]


def calendar(c: ResourceCalendar) -> dict[str, Any]:
    return calendars([c])[0]


def _hhmm(t: Any) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def calendar_revisions(items: Sequence[CalendarRevision]) -> list[dict[str, Any]]:
    ids = [r.pk for r in items]
    shifts: dict[uuid.UUID, list[CalendarShift]] = defaultdict(list)
    code_of: dict[uuid.UUID, str] = {}
    for s in CalendarShift.objects.filter(calendar_revision_id__in=ids).order_by("shift_code"):
        shifts[s.calendar_revision_id].append(s)
        code_of[s.pk] = s.shift_code
    breaks: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for b in CalendarBreak.objects.filter(calendar_revision_id__in=ids).order_by("start_local", "id"):
        breaks[b.shift_id].append(
            {
                "start_local": _hhmm(b.start_local),
                "end_local": _hhmm(b.end_local),
                "counts_as_work": b.counts_as_work,
            }
        )
    week: dict[uuid.UUID, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for w in CalendarWeekDay.objects.filter(calendar_revision_id__in=ids):
        week[w.calendar_revision_id][w.iso_weekday].append(code_of[w.shift_id])
    rot: dict[uuid.UUID, dict[str, dict[int, str]]] = defaultdict(lambda: defaultdict(dict))
    for d in CalendarRotationDay.objects.filter(calendar_revision_id__in=ids):
        rot[d.calendar_revision_id][d.crew_code][d.cycle_day] = code_of[d.shift_id] if d.shift_id else "-"
    exc: dict[uuid.UUID, dict[tuple[Any, str], dict[str, Any]]] = defaultdict(dict)
    for e in CalendarException.objects.filter(calendar_revision_id__in=ids).order_by(
        "exception_date", "kind"
    ):
        row = exc[e.calendar_revision_id].setdefault(
            (e.exception_date, e.kind),
            {"date": e.exception_date.isoformat(), "kind": e.kind, "shift_codes": [], "note": e.note or ""},
        )
        if e.shift_id:
            row["shift_codes"].append(code_of[e.shift_id])
    out = []
    for r in items:
        cycle = r.rotation_cycle_days
        crews = rot.get(r.pk, {})
        rotation = (
            {
                "cycle_days": cycle,
                "crews": [
                    {
                        "crew_code": crew,
                        "shift_sequence": [days.get(n, "-") for n in range(1, (cycle or 0) + 1)],
                    }
                    for crew, days in sorted(crews.items())
                ],
            }
            if cycle is not None
            else None
        )
        out.append(
            {
                "calendar_revision_id": str(r.pk),
                "calendar_id": str(r.calendar_id),
                "revision_no": r.revision_no,
                "status": r.status,
                "time_zone": r.time_zone,
                "valid_from": r.valid_from.isoformat(),
                "valid_to": r.valid_to.isoformat() if r.valid_to else None,
                "change_reason": r.change_reason or None,
                "shifts": [
                    {
                        "shift_code": s.shift_code,
                        "title_fa": s.title_fa,
                        "start_local": _hhmm(s.start_local),
                        "end_local": _hhmm(s.end_local),
                        "crosses_midnight": s.crosses_midnight,
                        "breaks": breaks.get(s.pk, []),
                    }
                    for s in shifts.get(r.pk, [])
                ],
                "week_pattern": [
                    {"iso_weekday": d, "shift_codes": sorted(codes)}
                    for d, codes in sorted(week.get(r.pk, {}).items())
                ],
                "rotation": rotation,
                "exceptions": list(exc.get(r.pk, {}).values()),
                "submitted_by": sid(r.submitted_by_id),
                "decided_by": sid(r.decided_by_id),
                "decided_at": utc(r.decided_at),
                "row_version": r.row_version,
            }
        )
    return out


def calendar_revision(r: CalendarRevision) -> dict[str, Any]:
    return calendar_revisions([r])[0]


def member(m: WorkforceMember) -> dict[str, Any]:
    return {
        "member_id": str(m.pk),
        "display_label": m.display_label,
        "user_id": sid(m.user_id),
        "home_line_id": sid(m.home_line_id),
        "crew_code": m.crew_code or None,
        "status": m.status,
        "row_version": m.row_version,
    }


def listed_member(m: WorkforceMember) -> dict[str, Any]:
    """In the list, where people of one name stand together (REV-1964, ``workforce.namesakes``)."""
    return {**member(m), "name_mark": m.name_mark}  # type: ignore[attr-defined]


def skill(s: SkillValidity) -> dict[str, Any]:
    return {
        "skill_validity_id": str(s.pk),
        "member_id": str(s.member_id),
        "resource_class_id": str(s.resource_class_id),
        "skill_status": s.skill_status,
        "valid_from": s.valid_from.isoformat(),
        "valid_to": s.valid_to.isoformat() if s.valid_to else None,
        "status": s.status,
        "proposed_by": str(s.proposed_by_id),
        "decided_by": sid(s.decided_by_id),
        "decided_at": utc(s.decided_at),
        "row_version": s.row_version,
    }


def absence(a: PlannedAbsence) -> dict[str, Any]:
    return {
        "absence_id": str(a.pk),
        "member_id": str(a.member_id),
        "start_at": utc_req(a.start_at),
        "end_at": utc_req(a.end_at),
        "kind": a.kind,
        "status": a.status,
        "row_version": a.row_version,
    }


def assignment(a: ShiftAssignment) -> dict[str, Any]:
    return {
        "shift_assignment_id": str(a.pk),
        "member_id": str(a.member_id),
        "line_id": str(a.line_id),
        "calendar_id": str(a.calendar_id),
        "crew_code": a.crew_code or None,
        "valid_from": a.valid_from.isoformat(),
        "valid_to": a.valid_to.isoformat() if a.valid_to else None,
        "status": a.status,
        "row_version": a.row_version,
    }


# =============================================================================================== maintenance
def machine(m: Machine) -> dict[str, Any]:
    return {
        "machine_id": str(m.pk),
        "code": m.code,
        "title_fa": m.title_fa,
        "resource_class_id": str(m.resource_class_id),
        "home_line_id": sid(m.home_line_id),
        "shared": m.shared,
        "slots_approved": m.slots_approved,
        "slots_proposed": m.slots_proposed,
        "status": m.status,
        "row_version": m.row_version,
    }


def downtime(d: Downtime) -> dict[str, Any]:
    return {
        "downtime_id": str(d.pk),
        "machine_id": str(d.machine_id),
        "kind": d.kind,
        "reason_text": d.reason_text,
        "reported_at": utc_req(d.reported_at),
        "start_at": utc_req(d.start_at),
        "estimated_recovery_at": utc(d.estimated_recovery_at),
        "actual_recovery_at": utc(d.actual_recovery_at),
        "status": d.status,
        "recorded_by": str(d.recorded_by_id),
        "row_version": d.row_version,
    }


# =============================================================================================== scenarios
def scenarios(items: Sequence[CapacityScenario]) -> list[dict[str, Any]]:
    ids = [s.pk for s in items]
    scope: dict[uuid.UUID, list[str]] = defaultdict(list)
    for sc_id, ol in (
        ScenarioOrderLine.objects.filter(scenario_id__in=ids)
        .order_by("order_line_id")
        .values_list("scenario_id", "order_line_id")
    ):
        scope[sc_id].append(str(ol))
    latest: dict[uuid.UUID, uuid.UUID] = {}
    for sc_id, rid in (
        ScenarioRun.objects.filter(scenario_id__in=ids)
        .order_by("scenario_id", "-queued_at", "-id")
        .values_list("scenario_id", "id")
    ):
        latest.setdefault(sc_id, rid)
    return [
        {
            "scenario_id": str(s.pk),
            "code": s.code,
            "title_fa": s.title_fa,
            "kind": s.kind,
            "status": s.status,
            "horizon_from": utc_req(s.horizon_from),
            "horizon_to": utc_req(s.horizon_to),
            "demand_scope": {
                "program_version_id": sid(s.program_version_id),
                "order_line_ids": scope.get(s.pk, []),
            },
            "base_schedule_version_id": sid(s.base_schedule_version_id),
            "repair_trigger_kind": s.repair_trigger_kind or None,
            "latest_run_id": sid(latest.get(s.pk)),
            "created_by": str(s.created_by_id),
            "row_version": s.row_version,
        }
        for s in items
    ]


def scenario(s: CapacityScenario) -> dict[str, Any]:
    return scenarios([s])[0]


def transfers(items: Sequence[ResourceTransfer]) -> list[dict[str, Any]]:
    ids = [t.pk for t in items]
    members: dict[uuid.UUID, list[str]] = defaultdict(list)
    for tid, mid in (
        ResourceTransferMember.objects.filter(transfer_id__in=ids)
        .order_by("member_id")
        .values_list("transfer_id", "member_id")
    ):
        members[tid].append(str(mid))
    machines: dict[uuid.UUID, list[str]] = defaultdict(list)
    for tid, mid in (
        ResourceTransferMachine.objects.filter(transfer_id__in=ids)
        .order_by("machine_id")
        .values_list("transfer_id", "machine_id")
    ):
        machines[tid].append(str(mid))
    return [
        {
            "transfer_id": str(t.pk),
            "scenario_id": str(t.scenario_id),
            "from_line_id": str(t.from_line_id),
            "to_line_id": str(t.to_line_id),
            "member_ids": members.get(t.pk, []),
            "machine_ids": machines.get(t.pk, []),
            "start_at": utc_req(t.start_at),
            "end_at": utc_req(t.end_at),
            "status": t.status,
            "donor_effect": transfer_effect(t.donor_effect),
            "receiver_effect": transfer_effect(t.receiver_effect),
            "net_effect": transfer_effect(t.net_effect, net=True),
            "computed_by_run_id": sid(t.computed_by_run_id),
            "proposed_by": str(t.proposed_by_id),
            "decided_by": sid(t.decided_by_id),
            "decided_at": utc(t.decided_at),
            "row_version": t.row_version,
        }
        for t in items
    ]


def transfer(t: ResourceTransfer) -> dict[str, Any]:
    return transfers([t])[0]


def estimate(e: PlanningEstimate) -> dict[str, Any]:
    return {
        "estimate_id": str(e.pk),
        "scenario_id": str(e.scenario_id),
        "opc_operation_id": str(e.opc_operation_id),
        "style_revision_id": str(e.style_revision_id),
        "durations": {
            "person_min_per_unit": dec_text(e.person_min_per_unit),
            "machine_min_per_unit": dec_text(e.machine_min_per_unit),
            "setup_person_min_per_batch": dec_text(e.setup_person_min_per_batch),
            "setup_machine_min_per_batch": dec_text(e.setup_machine_min_per_batch),
            "wait_calendar_min": dec_text(e.wait_calendar_min),
        },
        "confidence": e.confidence,
        "basis_text": e.basis_text,
        "status": e.status,
        "proposed_by": str(e.proposed_by_id),
        "decided_by": sid(e.decided_by_id),
        "row_version": e.row_version,
    }


def run(r: ScenarioRun) -> dict[str, Any]:
    blockers = [
        check_problem(
            str(code),
            FIRM_BLOCKER_FA.get(str(code), "تعهد قطعی از این اجرا ممکن نیست."),
            ref_kind="scenario_run",
            ref_id=str(r.pk),
        )
        for code in (r.firm_commit_blockers or [])
    ]
    return {
        "run_id": str(r.pk),
        "scenario_id": str(r.scenario_id),
        "scenario_kind": r.scenario_kind,
        "state": r.state,
        "solver_status": r.solver_status or None,
        "stop_reason": r.stop_reason or None,
        "objective_value": _num(r.objective_value),
        "best_bound": _num(r.best_bound),
        "relative_gap": _num(r.relative_gap),
        "time_limit_seconds": r.time_limit_seconds,
        "input_hash": r.input_hash,
        "rule_set_version": r.rule_set_version,
        "rule_set_status": r.rule_set_status,
        "calendar_revision_ids": [str(x) for x in (r.calendar_revision_ids or [])],
        "job_id": str(r.job_run_id),
        "approval_status": r.approval_status,
        "applied_schedule_version_id": sid(r.applied_schedule_version_id),
        "firm_commit_eligible": bool(r.firm_commit_eligible),
        "firm_commit_blockers": blockers,
        "error_code": r.error_code or None,
        "queued_at": utc_req(r.queued_at),
        "started_at": utc(r.started_at),
        "finished_at": utc(r.finished_at),
        "row_version": r.row_version,
    }


def finished(r: ScenarioRun) -> bool:
    return r.state not in (RunState.QUEUED, RunState.RUNNING, RunState.CANCEL_REQUESTED)


def _seq_labels(op_ids: set[uuid.UUID]) -> dict[uuid.UUID, tuple[str, str]]:
    return {
        pk: (seq, title)
        for pk, seq, title in OpcOperation.objects.filter(pk__in=op_ids).values_list(
            "pk", "seq_label", "title_fa"
        )
    }


def allocations(items: Sequence[ResourceAllocation]) -> list[dict[str, Any]]:
    labels = _seq_labels({a.opc_operation_id for a in items})
    return [
        {
            "allocation_id": str(a.pk),
            "run_id": str(a.run_id),
            "serial_id": str(a.serial_id),
            "order_line_id": str(a.order_line_id),
            "opc_operation_id": str(a.opc_operation_id),
            "seq_label": labels.get(a.opc_operation_id, ("", ""))[0],
            "resource_kind": a.resource_kind,
            "resource_id": str(a.resource_id),
            "slot_no": a.slot_no,
            "line_id": sid(a.line_id),
            "start_at": utc_req(a.start_at),
            "end_at": utc_req(a.end_at),
            "person_min": dec_text(a.person_min),
            "machine_min": dec_text(a.machine_min),
            "time_source": a.time_source,
            "fast_track": a.fast_track,
        }
        for a in items
    ]


def violation(v: ConstraintViolation) -> dict[str, Any]:
    return {
        "violation_id": str(v.pk),
        "run_id": str(v.run_id),
        "code": v.code,
        "severity": v.severity,
        "ref_kind": v.ref_kind or None,
        "ref_id": v.ref_id or None,
        "message_fa": v.message_fa,
        "owner_module": v.owner_module or None,
    }


def schedule_version(v: ScheduleVersion) -> dict[str, Any]:
    return {
        "schedule_version_id": str(v.pk),
        "version_no": v.version_no,
        "status": v.status,
        "source_run_id": str(v.source_run_id),
        "solver_status": v.solver_status,
        "relative_gap": _num(v.relative_gap),
        "horizon_from": utc_req(v.horizon_from),
        "horizon_to": utc_req(v.horizon_to),
        "input_hash": v.input_hash,
        "unverified_constraints": list(v.unverified_constraints or []),
        "approved_by": str(v.approved_by_id),
        "committed_by": str(v.committed_by_id),
        "committed_at": utc_req(v.committed_at),
        "row_version": v.row_version,
    }


def operation_rows(items: Sequence[Any]) -> list[dict[str, Any]]:
    from platform_core.planning.models import CommittedAllocation

    labels = _seq_labels({oi.opc_operation_id for oi in items})
    res: dict[uuid.UUID, list[str]] = defaultdict(list)
    for oid, rid in (
        CommittedAllocation.objects.filter(operation_instance_id__in=[oi.pk for oi in items])
        .order_by("resource_kind", "resource_id")
        .values_list("operation_instance_id", "resource_id")
    ):
        if str(rid) not in res[oid]:
            res[oid].append(str(rid))
    return [
        {
            "operation_instance_id": str(oi.pk),
            "schedule_version_id": str(oi.schedule_version_id),
            "serial_id": str(oi.serial_id),
            "order_line_id": str(oi.order_line_id),
            "opc_operation_id": str(oi.opc_operation_id),
            "seq_label": labels.get(oi.opc_operation_id, ("", ""))[0],
            "title_fa": labels.get(oi.opc_operation_id, ("", ""))[1],
            "line_id": sid(oi.line_id),
            "resource_ids": res.get(oi.pk, []),
            "start_at": utc_req(oi.start_at),
            "end_at": utc_req(oi.end_at),
            "priority_mode": oi.priority_mode,
            "frozen": oi.frozen,
            "blocked_reason_codes": [] if oi.time_standard_id else ["NO_APPROVED_STANDARD"],
        }
        for oi in items
    ]


def commitment(c: Commitment) -> dict[str, Any]:
    return {
        "commitment_id": str(c.pk),
        "serial_id": str(c.serial_id),
        "order_line_id": str(c.order_line_id),
        "version_no": c.version_no,
        "committed_date": c.committed_date.isoformat(),
        "requested_due_date": c.requested_due_date.isoformat() if c.requested_due_date else None,
        "firmness": c.firmness,
        "schedule_version_id": str(c.schedule_version_id),
        "status": c.status,
        "unverified_constraints": list(c.unverified_constraints or []),
        "created_at": utc_req(c.created_at),
    }


def fasttrack(f: FastTrackRequest) -> dict[str, Any]:
    return {
        "fasttrack_request_id": str(f.pk),
        "serial_id": str(f.serial_id),
        "order_line_id": str(f.order_line_id),
        "reason": f.reason,
        "valid_until": f.valid_until.isoformat() if f.valid_until else None,
        "status": f.status,
        "donor_impact_run_id": sid(f.donor_impact_run_id),
        "requested_by": str(f.requested_by_id),
        "decided_by": sid(f.decided_by_id),
        "decided_at": utc(f.decided_at),
        "row_version": f.row_version,
    }
