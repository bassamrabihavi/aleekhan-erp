"""``applyScenarioRun``: an APPROVED run becomes the COMMITTED schedule version (PHASE_05 / 05.3;
STATE_TRANSITIONS 8.5 / 8.6; Gate (b) / (d) / (e); INV-05-02, -03, -04, -07, -15, -17, -20; DEC-085 (a) /
DEC-013 (a) APPROVED).

One transaction (``planning.schedule.apply``, fresh MFA):

1. the run is of a committable kind (``SCENARIO_NOT_COMMITTABLE`` - WHAT_IF never becomes a schedule),
   SUCCEEDED (``RUN_NOT_FINISHED``) with a plan (``RUN_HAS_NO_PLAN``) and APPROVED (``RUN_NOT_APPROVED``);
   a replay of an
   applied run returns its version (idempotent);
2. every calendar revision the run used is APPROVED now (``CALENDAR_NOT_APPROVED``, DEC-013 (a));
3. the inputs are unchanged: the snapshot rebuilt with the run's ``as_of`` hashes to the stored hash
   (``INPUT_SNAPSHOT_STALE``, INV-05-15 - this also covers "another version was applied meanwhile");
3b. a scenario with a demand scope (``ScenarioOrderLine`` rows) covers every order line that holds a current
   commitment and is still released demand - otherwise the apply would silently supersede the commitments of
   the order lines outside the scope (``APPLY_SCOPE_INCOMPLETE``, REV-0532; frozen order lines carried by the
   snapshot count as covered when their open work is planned too, REV-1948). An unscoped scenario plans all
   released demand and is unaffected;
4. every frozen operation of the COMMITTED version is in the run unchanged (start, end, line, resources) -
   ``FROZEN_OPERATION_MOVED`` (INV-05-04 / -17; the 05.2 DB cannot check this);
5. the previous COMMITTED version -> SUPERSEDED, the new version (copy of the run's status, gap, hash and
   approver) with its operation instances and committed allocations, the serials' commitments (previous ->
   SUPERSEDED, new version n+1), sealed last; the run names its version.

Commitments (DEC-085 (a)): FIRM only when the run is ``firm_commit_eligible`` (approved rule set, approved
calendars, no estimate) **and** every operation of the serial is timed by a PUBLISHED standard (the package is
RELEASED by construction, INV-05-18); otherwise TENTATIVE (shown, never as firm). Every commitment lists the
constraints PHASE_05 cannot verify (MATERIAL, QUALITY_HOLD, WIP_PROGRESS + TOOL_PROMISE when a tool / rack is
needed; INV-05-20). Status: LATE when the committed date is after the requested due date, else ON_TRACK
(AT_RISK needs a threshold that is not decided - STATE_TRANSITIONS 8.9). A serial of the previous version that
is not in the new plan keeps no current commitment (its old one is SUPERSEDED); neither does one that is there
only with its frozen operations, because it owes nothing any more (REV-1942) or because its open work cannot
be planned (REV-1948) or does not fit into the horizon (REV-1952); the run names the reason.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing

from . import calendar_windows as cw
from .integration import carry_over
from .models import (
    COMMITTABLE,
    CapacityScenario,
    Commitment,
    CommitmentStatus,
    CommittedAllocation,
    ConstraintViolation,
    Firmness,
    OperationInstance,
    PriorityMode,
    ResourceAllocation,
    RunApproval,
    RunState,
    ScenarioOrderLine,
    ScenarioRun,
    ScheduleStatus,
    ScheduleVersion,
)
from .p5common import authorize, check_version, lock, record5
from .refusals import R5, Violation, refuse
from .snapshot import build_snapshot, demand_rows, snapshot_hash

APPLY: Final = "planning.schedule.apply"
SV_RES: Final = "planning.schedule_version"
CM_RES: Final = "planning.commitment"


def _standards_firm(ids: set[str]) -> bool:
    """DEC-011 items 7 / 8, checked again at apply (a standard may be flagged between the run and the apply):
    every standard is MEASURED and not flagged for re-study - an estimate «تخمین» is never a FIRM
    commitment."""
    from platform_core.engineering.time_models import StandardBasis, TimeStandard

    return TimeStandard.objects.filter(
        pk__in=list(ids), basis=StandardBasis.MEASURED, revalidation_required=False
    ).count() == len(ids)


def _min_of(snap: dict[str, Any], t: dt.datetime) -> int:
    return int((t - dt.datetime.fromisoformat(snap["horizon_from"])).total_seconds() // 60)


def _plan_from_run(r: ScenarioRun, snap: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Operation key -> start / end (minutes), line, resources; WAIT operations derived from predecessors.
    Of a serial without open work in the plan (:func:`without_open_work`) only the fixed work is in it."""
    plan: dict[str, dict[str, Any]] = {}
    for a in ResourceAllocation.objects.filter(run=r).order_by(
        "serial_id", "opc_operation_id", "resource_kind"
    ):
        key = f"{a.serial_id}:{a.opc_operation_id}"
        p = plan.setdefault(
            key,
            {
                "start": _min_of(snap, a.start_at),
                "end": _min_of(snap, a.end_at),
                "line": str(a.line_id) if a.line_id else None,
                "resources": [],
            },
        )
        p["resources"].append([a.resource_kind, str(a.resource_id), int(a.slot_no)])
    frozen = {f["instance_id"]: f for f in snap["frozen"]}
    ops = sorted(snap["operations"], key=lambda o: o["key"])
    scheduled = {k.split(":")[0] for k in plan}
    for o in ops:
        if o["fixed"] is not None:
            f = frozen[o["frozen"]]
            plan.setdefault(
                o["key"],
                {"start": f["start"], "end": f["end"], "line": f["line_id"], "resources": f["resources"]},
            )
            scheduled.add(o["serial_id"])
    scheduled -= without_open_work(r)
    changed = True
    while changed:  # WAIT operations: end of the last predecessor, not before the release (solver)
        changed = False
        for o in ops:
            if o["key"] in plan or o["op_kind"] != "WAIT" or o["serial_id"] not in scheduled:
                continue
            preds = [plan.get(pk) for pk in o["preds"]]
            if any(p is None for p in preds):
                continue
            start = max([int(snap["release_minute"]), *(int(p["end"]) for p in preds if p is not None)])
            line = next(
                (p["line"] for k, p in plan.items() if k.startswith(o["serial_id"] + ":") and p["line"]), None
            )
            plan[o["key"]] = {
                "start": start,
                "end": start + int(o["duration"]),
                "line": line,
                "resources": [],
            }
            changed = True
    return plan


def _frozen_moved(snap: dict[str, Any], plan: dict[str, dict[str, Any]]) -> bool:
    for f in snap["frozen"]:
        p = plan.get(f"{f['serial_id']}:{f['opc_operation_id']}")
        if p is None or (p["start"], p["end"], p["line"]) != (f["start"], f["end"], f["line_id"]):
            return True
        mine = sorted(tuple(x) for x in p["resources"])
        theirs = sorted(tuple(x) for x in f["resources"] if x[0] in ("PERSON", "MACHINE"))
        if mine != theirs:
            return True
    return False


def uncovered_commitments(
    scope: set[str], covered: set[str], held: set[str], in_demand: set[str]
) -> list[str]:
    """Pure (REV-0532): order lines with a current commitment that a scoped apply would drop. ``scope`` = the
    scenario's order lines (empty = unscoped: all released demand is planned, nothing is dropped by scope);
    ``covered`` = order lines that the run plans (incl. frozen ones whose open work it plans);
    ``held`` = order lines of current commitments; ``in_demand`` = order lines still released demand."""
    if not scope:
        return []
    return sorted((held & in_demand) - scope - covered)


def _refuse_incomplete_scope(sc: CapacityScenario, snap: dict[str, Any], left: set[str]) -> None:
    scope = {
        str(x) for x in ScenarioOrderLine.objects.filter(scenario=sc).values_list("order_line_id", flat=True)
    }
    if not scope:
        return
    held = {
        str(x)
        for x in Commitment.objects.exclude(status=CommitmentStatus.SUPERSEDED).values_list(
            "order_line_id", flat=True
        )
    }
    covered = {str(s["order_line_id"]) for s in snap["serials"] if s["serial_id"] not in left}
    in_demand = {str(row["order_line_id"]) for row in demand_rows()}
    if uncovered_commitments(scope, covered, held, in_demand):
        refuse(
            R5.APPLY_SCOPE_INCOMPLETE,
            field="scope",
            detail="order lines outside the scenario scope hold commitments; plan them in the scenario",
        )


def apply_scenario_run(
    caller: Caller, run_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ScheduleVersion:
    authorize(caller, APPLY)
    replay: uuid.UUID | None = None
    out: ScheduleVersion | None = None
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        r = lock(ScenarioRun, run_id)
        if r.applied_schedule_version_id is not None:  # replay: the same version, no second write
            replay = r.applied_schedule_version_id
            raise NothingToDo()
        check_version(r, expected_version)
        if r.scenario_kind not in COMMITTABLE:
            refuse(
                R5.SCENARIO_NOT_COMMITTABLE, field="kind", detail="WHAT_IF output never becomes a schedule"
            )
        if r.state != RunState.SUCCEEDED:
            refuse(R5.RUN_NOT_FINISHED, field="state")
        if r.solver_status not in ("OPTIMAL", "FEASIBLE"):
            refuse(R5.RUN_HAS_NO_PLAN, field="solver_status")
        if r.approval_status != RunApproval.APPROVED or r.decided_by_id is None:
            refuse(R5.RUN_NOT_APPROVED, field="approval_status")
        approver = r.decided_by_id
        assert approver is not None
        snap: dict[str, Any] = r.input_snapshot
        from platform_core.resources.models import CalendarRevision

        used = [str(x) for x in r.calendar_revision_ids]
        approved = {
            str(x)
            for x in CalendarRevision.objects.filter(pk__in=used, status="APPROVED").values_list(
                "pk", flat=True
            )
        }
        if not used or set(used) != approved:
            refuse(R5.CALENDAR_NOT_APPROVED, field="calendar_revision_ids")
        sc = CapacityScenario.objects.select_for_update().get(pk=r.scenario_id)
        current = ScheduleVersion.objects.select_for_update().filter(status=ScheduleStatus.COMMITTED).first()
        rebuilt = build_snapshot(sc, as_of=dt.datetime.fromisoformat(snap["as_of"]))
        if snapshot_hash(rebuilt) != r.input_hash:
            refuse(
                R5.INPUT_SNAPSHOT_STALE, field="input_hash", detail="inputs changed since the run was queued"
            )
        left = without_open_work(r)
        _refuse_incomplete_scope(sc, snap, left)
        plan = _plan_from_run(r, snap)
        if _frozen_moved(snap, plan):
            refuse(
                R5.FROZEN_OPERATION_MOVED,
                field="run",
                detail="a frozen operation is not carried over unchanged",
            )
        serials = {s["serial_id"]: s for s in snap["serials"]}
        ops = {o["key"]: o for o in snap["operations"]}
        if current is not None:
            ScheduleVersion.objects.filter(pk=current.pk).update(
                status=ScheduleStatus.SUPERSEDED, superseded_at=Now(), updated_at=Now()
            )
            current.refresh_from_db()
            record5(
                uow,
                resource=SV_RES,
                verb="supersede",
                event="superseded",
                obj=current,
                payload={"id": str(current.pk), "version_no": current.version_no, "status": current.status},
            )
        by_serial: dict[str, list[str]] = defaultdict(list)
        for key in plan:
            by_serial[key.split(":")[0]].append(key)
        unverified = sorted({u for sid in by_serial for u in serials[sid]["unverified"]})
        no = (ScheduleVersion.objects.aggregate(m=Max("version_no"))["m"] or 0) + 1
        v = ScheduleVersion.objects.create(
            version_no=no,
            source_run=r,
            solver_status=r.solver_status,
            relative_gap=r.relative_gap,
            horizon_from=sc.horizon_from,
            horizon_to=sc.horizon_to,
            input_hash=r.input_hash,
            unverified_constraints=unverified,
            approved_by_id=approver,
            committed_by_id=caller.user_id,
        )
        h0 = dt.datetime.fromisoformat(snap["horizon_from"])
        frozen_keys = {f"{f['serial_id']}:{f['opc_operation_id']}" for f in snap["frozen"]}
        n_ops = 0
        for key in sorted(plan):
            o, p = ops[key], plan[key]
            s = serials[o["serial_id"]]
            inst = OperationInstance.objects.create(
                schedule_version=v,
                order_line_id=s["order_line_id"],
                serial_id=o["serial_id"],
                opc_operation_id=o["opc_operation_id"],
                quantity=o["quantity"],
                uom_id=s["uom"],
                time_standard_id=o["time_standard_id"],
                line_id=p["line"],
                start_at=h0 + dt.timedelta(minutes=int(p["start"])),
                end_at=h0 + dt.timedelta(minutes=int(p["end"])),
                frozen=key in frozen_keys,
                priority_mode=PriorityMode.FAST_TRACK if s["fast_track"] else PriorityMode.NORMAL,
            )
            n_ops += 1
            for kind, rid, slot in p["resources"]:
                if kind not in ("PERSON", "MACHINE"):  # TOOL / RACK are never written in PHASE_05 (INV-05-19)
                    continue
                CommittedAllocation.objects.create(
                    schedule_version=v,
                    operation_instance=inst,
                    resource_kind=kind,
                    resource_id=rid,
                    slot_no=int(slot),
                    line_id=p["line"],
                    start_at=inst.start_at,
                    end_at=inst.end_at,
                    person_min=o["person_minutes"] if kind == "PERSON" else None,
                    machine_min=o["machine_minutes"] if kind == "MACHINE" else None,
                )
        superseded = list(
            Commitment.objects.select_for_update()
            .exclude(status=CommitmentStatus.SUPERSEDED)
            .order_by("serial_id")
        )
        for c in superseded:
            Commitment.objects.filter(pk=c.pk).update(status=CommitmentStatus.SUPERSEDED, updated_at=Now())
            c.refresh_from_db()
            _commitment_event(uow, c)
        n_cm = 0
        for sid in sorted(by_serial):
            s = serials[sid]
            if sid in left:
                continue
            end = max(h0 + dt.timedelta(minutes=int(plan[k]["end"])) for k in by_serial[sid])
            committed_date = cw.local_day(end - dt.timedelta(microseconds=1))
            firm = (
                r.firm_commit_eligible
                and s["firm_ok"]
                and all(
                    ops[k]["time_source"] == "PUBLISHED_STANDARD" and ops[k]["time_standard_id"]
                    for k in by_serial[sid]
                )
                and _standards_firm({ops[k]["time_standard_id"] for k in by_serial[sid]})
            )
            from platform_core.commercial.models import CustomerOrderLine

            due = (
                CustomerOrderLine.objects.filter(pk=s["order_line_id"])
                .values_list("requested_due_date", flat=True)
                .first()
            )
            last = Commitment.objects.filter(serial_id=sid).aggregate(m=Max("version_no"))["m"] or 0
            c = Commitment.objects.create(
                serial_id=sid,
                order_line_id=s["order_line_id"],
                version_no=last + 1,
                committed_date=committed_date,
                requested_due_date=due,
                firmness=Firmness.FIRM if firm else Firmness.TENTATIVE,
                schedule_version=v,
                status=CommitmentStatus.LATE
                if due is not None and committed_date > due
                else CommitmentStatus.ON_TRACK,
                unverified_constraints=list(s["unverified"]),
                created_by_id=caller.user_id,
            )
            n_cm += 1
            _commitment_event(uow, c)
        if current is not None:  # 05.6: open repair needs of the superseded version are closed / carried over
            carry_over(uow, current, v, snapshot_at=dt.datetime.fromisoformat(snap["as_of"]))
        ScheduleVersion.objects.filter(pk=v.pk).update(sealed=True, updated_at=Now())
        ScenarioRun.objects.filter(pk=r.pk).update(
            applied_schedule_version=v, updated_by_id=caller.user_id, updated_at=Now()
        )
        v.refresh_from_db()
        record5(
            uow,
            resource=SV_RES,
            verb="commit",
            event="committed",
            obj=v,
            payload={
                "id": str(v.pk),
                "version_no": v.version_no,
                "source_run_id": str(r.pk),
                "status": v.status,
                "operations": n_ops,
                "commitments": n_cm,
            },
            after={"source_run_id": str(r.pk), "firm_commit_eligible": r.firm_commit_eligible},
        )
        out = v
    if replay is not None:
        return ScheduleVersion.objects.get(pk=replay)
    assert out is not None
    return out


def _commitment_event(uow: Any, c: Commitment) -> None:
    record5(
        uow,
        resource=CM_RES,
        verb="write" if c.status != CommitmentStatus.SUPERSEDED else "supersede",
        event="changed",
        obj=c,
        payload={
            "id": str(c.pk),
            "serial_id": str(c.serial_id),
            "version_no": c.version_no,
            "firmness": c.firmness,
            "status": c.status,
            "schedule_version_id": str(c.schedule_version_id),
        },
    )


def without_open_work(r: ScenarioRun) -> set[str]:
    """Serials of a run whose open work is not in its plan: no date and no commitment follows from it. Either
    the snapshot had nothing to plan for them (``carried_only``) or the solver left them out because they do
    not fit (REV-1952); the run says so with its CAPACITY_INSUFFICIENT rows, which are written once."""
    snap: dict[str, Any] = r.input_snapshot or {}
    carried = {str(s["serial_id"]) for s in snap.get("serials", []) if s.get("carried_only")}
    rows = ConstraintViolation.objects.filter(
        run=r, code=Violation.CAPACITY_INSUFFICIENT.value, ref_kind="serial"
    )
    return carried | {str(x) for x in rows.values_list("ref_id", flat=True)}


def run_commitment_impact(r: ScenarioRun) -> list[dict[str, Any]]:
    """Which current commitments a run would move, by how many days (FastTrack donor impact, page 3 card)."""
    snap: dict[str, Any] = r.input_snapshot
    h0 = dt.datetime.fromisoformat(snap["horizon_from"])
    left = without_open_work(r)
    ends: dict[str, dt.datetime] = {}
    for a in ResourceAllocation.objects.filter(run=r):
        sid = str(a.serial_id)
        if sid in left:
            continue
        ends[sid] = max(ends.get(sid, h0), a.end_at)
    out = []
    for c in Commitment.objects.exclude(status=CommitmentStatus.SUPERSEDED).order_by("serial_id"):
        sid = str(c.serial_id)
        planned = cw.local_day(ends[sid] - dt.timedelta(microseconds=1)) if sid in ends else None
        slip = (planned - c.committed_date).days if planned is not None else None
        out.append(
            {
                "serial_id": sid,
                "committed_date": c.committed_date.isoformat(),
                "planned_date": planned.isoformat() if planned else None,
                "slip_days": slip,
                "unscheduled": planned is None,
            }
        )
    return out
