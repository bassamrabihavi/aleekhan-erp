"""Capacity scenarios, scope, schedule repair, resource transfers and planning estimates (PHASE_05 / 05.3;
STATE_TRANSITIONS 8.4 / 8.7; Gate (c) / (d); INV-05-03, -09, -13; DEC-091 (a), DEC-085 (a) APPROVED).

* :func:`create_scenario` (``planning.scenario.manage``): kind WHAT_IF / WHAT_IF_UNVERIFIED / COMMIT_CANDIDATE
  (REPAIR only through :func:`start_schedule_repair`); the kind never changes (DB). Horizon at most
  ``MAX_HORIZON_DAYS`` (TECHNICAL DEFAULT, model size).
* :func:`set_scenario_scope`: the order lines the scenario plans (DRAFT only; empty = all firm demand).
* :func:`start_schedule_repair`: a REPAIR scenario on the COMMITTED version (``If-Match`` of that version;
  trigger DOWNTIME / ABSENCE / CALENDAR_CHANGE / MANUAL); nothing in the committed schedule moves until a
  REPAIR
  run is approved and applied.
* Transfers (DEC-091 (a)): proposed by a planner with the moved persons / machines - each person must be
  assigned to the **donor** line in the period, each machine homed there (05.2 gap closed here:
  ``TRANSFER_MEMBER_NOT_ON_DONOR_LINE`` / ``TRANSFER_MACHINE_NOT_ON_DONOR_LINE``); effects are computed by a
  finished run of the same scenario (``runs._transfer_effects``); approval (``planning.transfer.approve``, MFA
  + BA, approver != proposer) only with effects (``TRANSFER_EFFECT_NOT_COMPUTED``). An approved transfer
  changes only its scenario; it becomes real only through ``applyScenarioRun``. The ``proposed`` event names
  the donor line, so its supervisor is notified (05.6 consumer).
* Planning estimates exist only in WHAT_IF_UNVERIFIED scenarios (``ESTIMATE_SCENARIO_NOT_UNVERIFIED``);
  approval (``planning.estimate.approve``, approver != proposer) makes them usable in that scenario only.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engine.errors import FieldError, NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.maintenance.models import Machine, MachineStatus
from platform_core.resources.models import LineInstance
from platform_core.workforce.models import AssignmentStatus, ShiftAssignment, WorkforceMember

from .common import CODE_PATTERN
from .machines import ESTIMATE, SCENARIO, TRANSFER
from .models import (
    RUN_ACTIVE,
    CapacityScenario,
    EstimateConfidence,
    EstimateStatus,
    PlanningEstimate,
    RepairTrigger,
    ResourceTransfer,
    ResourceTransferMachine,
    ResourceTransferMember,
    ScenarioKind,
    ScenarioOrderLine,
    ScenarioRun,
    ScenarioStatus,
    ScheduleStatus,
    ScheduleVersion,
    TransferStatus,
)
from .p5common import (
    authorize,
    check_version,
    decimal_text,
    edge5,
    interval,
    lock,
    not_same,
    reason5,
    record5,
    text5,
    uuid5_of,
)
from .refusals import R5, refuse
from .snapshot import MAX_HORIZON_DAYS

SC_MANAGE: Final = "planning.scenario.manage"
TRANSFER_APPROVE: Final = "planning.transfer.approve"
ESTIMATE_APPROVE: Final = "planning.estimate.approve"
SC_RES: Final = "planning.capacity_scenario"
TR_RES: Final = "planning.resource_transfer"
EST_RES: Final = "planning.estimate"
_CODE_RE: Final = re.compile(CODE_PATTERN)
_USER_KINDS: Final = (ScenarioKind.WHAT_IF, ScenarioKind.WHAT_IF_UNVERIFIED, ScenarioKind.COMMIT_CANDIDATE)


def _sc_payload(sc: CapacityScenario) -> dict[str, Any]:
    return {"id": str(sc.pk), "kind": sc.kind, "status": sc.status}


def _horizon(start: Any, end: Any) -> tuple[dt.datetime, dt.datetime]:
    s, e = interval(start, end, field="horizon_from")
    # planning counts whole minutes: another second would shift frozen work against its version (REV-1957)
    odd = [f for f, t in (("horizon_from", s), ("horizon_to", e)) if t.second or t.microsecond]
    if odd:
        refuse(
            R5.INVALID,
            field=odd[0],
            detail="a horizon starts and ends on a whole minute",
            extra=tuple(FieldError(f, R5.INVALID.value) for f in odd[1:]),
        )
    if e - s > dt.timedelta(days=MAX_HORIZON_DAYS):
        refuse(R5.HORIZON_TOO_LONG, field="horizon_to")
    return s, e


def _code(value: Any) -> str:
    code = text5(value, field="code", max_len=32, required=True)
    if not _CODE_RE.fullmatch(code):
        refuse(R5.INVALID, field="code")
    if CapacityScenario.objects.filter(code=code).exists():
        refuse(R5.INVALID, field="code", detail="the scenario code is taken")
    return code


def _draft(sc: CapacityScenario) -> None:
    if sc.status != ScenarioStatus.DRAFT:
        refuse(R5.SCENARIO_NOT_DRAFT, field="scenario")


def _bump(sc: CapacityScenario, caller: Caller) -> None:
    CapacityScenario.objects.filter(pk=sc.pk).update(updated_by_id=caller.user_id, updated_at=Now())


# ------------------------------------------------------------------------------------------- scenarios
def create_scenario(
    caller: Caller,
    *,
    code: str,
    title_fa: str,
    kind: str,
    horizon_from: dt.datetime,
    horizon_to: dt.datetime,
    program_version_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> CapacityScenario:
    authorize(caller, SC_MANAGE)
    if kind not in _USER_KINDS:
        refuse(R5.INVALID, field="kind", detail="REPAIR scenarios start from startScheduleRepair")
    h0, h1 = _horizon(horizon_from, horizon_to)
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        sc = CapacityScenario.objects.create(
            code=_code(code),
            title_fa=title,
            kind=kind,
            horizon_from=h0,
            horizon_to=h1,
            program_version_id=program_version_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        sc.refresh_from_db()
        record5(uow, resource=SC_RES, verb="create", event="created", obj=sc, payload=_sc_payload(sc))
    return sc


def set_scenario_scope(
    caller: Caller,
    scenario_id: uuid.UUID,
    *,
    expected_version: int,
    order_line_ids: Sequence[uuid.UUID],
    request_id: uuid.UUID | None = None,
) -> CapacityScenario:
    authorize(caller, SC_MANAGE)
    wanted = sorted({uuid5_of(x, field="order_line_ids") for x in order_line_ids})
    with unit_of_work(caller.context(request_id)) as uow:
        sc = lock(CapacityScenario, scenario_id)
        check_version(sc, expected_version)
        _draft(sc)
        if CustomerOrderLine.objects.filter(pk__in=wanted).count() != len(wanted):
            refuse(R5.INVALID, field="order_line_ids")
        ScenarioOrderLine.objects.filter(scenario=sc).exclude(order_line_id__in=wanted).delete()
        have = set(ScenarioOrderLine.objects.filter(scenario=sc).values_list("order_line_id", flat=True))
        ScenarioOrderLine.objects.bulk_create(
            [
                ScenarioOrderLine(scenario=sc, order_line_id=x, created_by_id=caller.user_id)
                for x in wanted
                if x not in have
            ]
        )
        _bump(sc, caller)
        sc.refresh_from_db()
        record5(
            uow,
            resource=SC_RES,
            verb="set_scope",
            event="scope_changed",
            obj=sc,
            payload=_sc_payload(sc),
            after={"order_lines": len(wanted)},
        )
    return sc


def archive_scenario(
    caller: Caller, scenario_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CapacityScenario:
    authorize(caller, SC_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        sc = lock(CapacityScenario, scenario_id)
        check_version(sc, expected_version)
        edge5(SCENARIO, sc.status, ScenarioStatus.ARCHIVED)
        if ScenarioRun.objects.filter(scenario=sc, state__in=RUN_ACTIVE).exists():
            refuse(R5.RUN_ALREADY_ACTIVE, field="scenario")
        CapacityScenario.objects.filter(pk=sc.pk).update(
            status=ScenarioStatus.ARCHIVED, updated_by_id=caller.user_id, updated_at=Now()
        )
        sc.refresh_from_db()
        record5(uow, resource=SC_RES, verb="archive", event="archived", obj=sc, payload=_sc_payload(sc))
    return sc


def start_schedule_repair(
    caller: Caller,
    *,
    schedule_version_id: uuid.UUID,
    expected_version: int,
    trigger_kind: str,
    code: str,
    title_fa: str,
    trigger_ref: uuid.UUID | None = None,
    horizon_from: dt.datetime | None = None,
    horizon_to: dt.datetime | None = None,
    request_id: uuid.UUID | None = None,
) -> CapacityScenario:
    """A REPAIR scenario on the COMMITTED version; the committed schedule itself is not touched."""
    authorize(caller, SC_MANAGE)
    if trigger_kind not in RepairTrigger.values:
        refuse(R5.INVALID, field="trigger_kind")
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        v = ScheduleVersion.objects.select_for_update().filter(pk=schedule_version_id).first()
        if v is None:
            raise NotFound()
        check_version(v, expected_version)
        if v.status != ScheduleStatus.COMMITTED:
            refuse(R5.NO_COMMITTED_SCHEDULE, field="schedule_version_id")
        h0, h1 = _horizon(horizon_from or v.horizon_from, horizon_to or v.horizon_to)
        sc = CapacityScenario.objects.create(
            code=_code(code),
            title_fa=title,
            kind=ScenarioKind.REPAIR,
            horizon_from=h0,
            horizon_to=h1,
            base_schedule_version=v,
            repair_trigger_kind=trigger_kind,
            repair_trigger_ref=trigger_ref,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        sc.refresh_from_db()
        record5(
            uow,
            resource=SC_RES,
            verb="start_repair",
            event="repair_started",
            obj=sc,
            payload={**_sc_payload(sc), "base_schedule_version_id": str(v.pk), "trigger": trigger_kind},
        )
    return sc


# ------------------------------------------------------------------------------------------- transfers
def _tr_payload(t: ResourceTransfer) -> dict[str, Any]:
    return {
        "id": str(t.pk),
        "scenario_id": str(t.scenario_id),
        "from_line_id": str(t.from_line_id),
        "to_line_id": str(t.to_line_id),
        "status": t.status,
    }


def _on_donor_line(member_id: uuid.UUID, line_id: uuid.UUID, start: dt.datetime, end: dt.datetime) -> bool:
    """The member is assigned to the donor line for the whole transfer period (ACTIVE assignment)."""
    from .calendar_windows import local_day

    first, last = local_day(start), local_day(end - dt.timedelta(microseconds=1))
    return (
        ShiftAssignment.objects.filter(
            member_id=member_id, line_id=line_id, status=AssignmentStatus.ACTIVE, valid_from__lte=first
        )
        .exclude(valid_to__isnull=False, valid_to__lte=last)
        .exists()
    )


def propose_resource_transfer(
    caller: Caller,
    scenario_id: uuid.UUID,
    *,
    from_line_id: uuid.UUID,
    to_line_id: uuid.UUID,
    start_at: dt.datetime,
    end_at: dt.datetime,
    reason: str,
    member_ids: Sequence[uuid.UUID] = (),
    machine_ids: Sequence[uuid.UUID] = (),
    request_id: uuid.UUID | None = None,
) -> ResourceTransfer:
    authorize(caller, SC_MANAGE)
    why = reason5(reason)
    s, e = interval(start_at, end_at)
    if from_line_id == to_line_id:
        refuse(R5.INVALID, field="to_line_id", detail="donor and receiver are different lines")
    members = sorted({uuid5_of(x, field="member_ids") for x in member_ids})
    machines = sorted({uuid5_of(x, field="machine_ids") for x in machine_ids})
    if not members and not machines:
        refuse(R5.TRANSFER_EMPTY, field="member_ids")
    with unit_of_work(caller.context(request_id)) as uow:
        sc = lock(CapacityScenario, scenario_id)
        _draft(sc)
        if s < sc.horizon_from or e > sc.horizon_to:
            refuse(R5.OUTSIDE_HORIZON, field="start_at")
        if LineInstance.objects.filter(pk__in=[from_line_id, to_line_id]).count() != 2:
            refuse(R5.INVALID, field="from_line_id")
        for mid in members:
            if not WorkforceMember.objects.filter(pk=mid).exists():
                refuse(R5.INVALID, field="member_ids")
            if not _on_donor_line(mid, from_line_id, s, e):
                refuse(R5.TRANSFER_MEMBER_NOT_ON_DONOR_LINE, field="member_ids")
        for mid in machines:
            if (
                not Machine.objects.filter(pk=mid, home_line_id=from_line_id)
                .exclude(status=MachineStatus.RETIRED)
                .exists()
            ):
                refuse(R5.TRANSFER_MACHINE_NOT_ON_DONOR_LINE, field="machine_ids")
        t = ResourceTransfer.objects.create(
            scenario=sc,
            from_line_id=from_line_id,
            to_line_id=to_line_id,
            start_at=s,
            end_at=e,
            reason=why,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        ResourceTransferMember.objects.bulk_create(
            [ResourceTransferMember(transfer=t, member_id=m) for m in members]
        )
        ResourceTransferMachine.objects.bulk_create(
            [ResourceTransferMachine(transfer=t, machine_id=m) for m in machines]
        )
        _bump(sc, caller)
        t.refresh_from_db()
        record5(
            uow, resource=TR_RES, verb="propose", event="proposed", obj=t, payload=_tr_payload(t), reason=why
        )
    return t


def remove_resource_transfer(
    caller: Caller,
    transfer_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> ResourceTransfer:
    authorize(caller, SC_MANAGE)
    why = reason5(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        t = lock(ResourceTransfer, transfer_id)
        check_version(t, expected_version)
        edge5(TRANSFER, t.status, TransferStatus.REMOVED)
        _draft(CapacityScenario.objects.get(pk=t.scenario_id))
        ResourceTransfer.objects.filter(pk=t.pk).update(
            status=TransferStatus.REMOVED, decision_reason=why, updated_by_id=caller.user_id, updated_at=Now()
        )
        t.refresh_from_db()
        record5(
            uow, resource=TR_RES, verb="remove", event="removed", obj=t, payload=_tr_payload(t), reason=why
        )
    return t


def decide_resource_transfer(
    caller: Caller,
    transfer_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> ResourceTransfer:
    authorize(caller, TRANSFER_APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = TransferStatus.APPROVED if approve else TransferStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        t = lock(ResourceTransfer, transfer_id)
        check_version(t, expected_version)
        not_same(caller, t.proposed_by_id, R5.DECIDER_IS_PROPOSER, field="transfer")
        edge5(TRANSFER, t.status, target)
        _draft(CapacityScenario.objects.get(pk=t.scenario_id))
        if approve and (t.computed_by_run_id is None or t.net_effect is None):
            refuse(
                R5.TRANSFER_EFFECT_NOT_COMPUTED,
                field="transfer",
                detail="run the scenario first (DEC-091 (a))",
            )
        ResourceTransfer.objects.filter(pk=t.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        t.refresh_from_db()
        record5(
            uow,
            resource=TR_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=t,
            payload=_tr_payload(t),
            reason=note,
        )
    return t


# ------------------------------------------------------------------------------------------- estimates
_DURATIONS: Final = (
    "person_min_per_unit",
    "machine_min_per_unit",
    "setup_person_min_per_batch",
    "setup_machine_min_per_batch",
    "wait_calendar_min",
)


def create_planning_estimate(
    caller: Caller,
    scenario_id: uuid.UUID,
    *,
    opc_operation_id: uuid.UUID,
    style_revision_id: uuid.UUID,
    confidence: str,
    basis_text: str,
    durations: dict[str, Any],
    request_id: uuid.UUID | None = None,
) -> PlanningEstimate:
    """A scenario-only duration estimate (never a standard); every duration given as text (NULL = unknown)."""
    authorize(caller, SC_MANAGE)
    if confidence not in EstimateConfidence.values:
        refuse(R5.INVALID, field="confidence")
    basis = text5(basis_text, field="basis_text", max_len=1000, required=True, min_len=3)
    unknown = set(durations) - set(_DURATIONS)
    if unknown:
        refuse(R5.INVALID, field=sorted(unknown)[0])
    values: dict[str, Decimal | None] = {
        k: (
            decimal_text(durations[k], field=k, scale=4, positive=False)
            if durations.get(k) not in (None, "")
            else None
        )
        for k in _DURATIONS
    }
    if all(v is None for v in values.values()):
        refuse(R5.REQUIRED, field="durations")
    with unit_of_work(caller.context(request_id)) as uow:
        sc = lock(CapacityScenario, scenario_id)
        _draft(sc)
        if sc.kind != ScenarioKind.WHAT_IF_UNVERIFIED:
            refuse(R5.ESTIMATE_SCENARIO_NOT_UNVERIFIED, field="scenario")
        e = PlanningEstimate.objects.create(
            scenario=sc,
            opc_operation_id=opc_operation_id,
            style_revision_id=style_revision_id,
            confidence=confidence,
            basis_text=basis,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **values,
        )
        e.refresh_from_db()
        record5(
            uow,
            resource=EST_RES,
            verb="propose",
            event="proposed",
            obj=e,
            payload={"id": str(e.pk), "scenario_id": str(sc.pk), "status": e.status},
        )
    return e


def decide_planning_estimate(
    caller: Caller,
    estimate_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> PlanningEstimate:
    authorize(caller, ESTIMATE_APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = EstimateStatus.APPROVED if approve else EstimateStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        e = lock(PlanningEstimate, estimate_id)
        check_version(e, expected_version)
        not_same(caller, e.proposed_by_id, R5.DECIDER_IS_PROPOSER, field="estimate")
        edge5(ESTIMATE, e.status, target)
        _draft(CapacityScenario.objects.get(pk=e.scenario_id))
        PlanningEstimate.objects.filter(pk=e.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        e.refresh_from_db()
        record5(
            uow,
            resource=EST_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=e,
            payload={"id": str(e.pk), "scenario_id": str(e.scenario_id), "status": e.status},
            reason=note,
        )
    return e
