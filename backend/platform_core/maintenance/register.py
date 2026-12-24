"""Machine register and downtime use cases (PHASE_05 / 05.4; page 51 phase-5 part; DEC-087 (= N5-4 (a))
PROVISIONAL, DEC-068; C-179, INV-05-11, TC11).

* Machines (``maintenance.machine.manage``): one physical machine = one resource for every line (TC08), a
  resource class of kind MACHINE_CLASS, optional home line, ``shared`` flag, a PROPOSED parallel slot count.
  The slot count is used only when approved (``maintenance.machine.approve``, fresh MFA, approver !=
  proposer); a new proposal clears the approval (capacity 1 until approved again, C-179). Retire: never
  while the COMMITTED schedule uses the machine in the future (``MACHINE_IN_COMMITTED_SCHEDULE``; DB trigger
  as second line); a slot cut below a slot the committed schedule uses in the future is refused the same way.
* Downtime (``maintenance.downtime.record``; LINE scope of the machine's home line for the line supervisor):
  OPEN from ``start_at`` to the estimated recovery (NULL = open-ended: unavailable to the end of every
  horizon, INV-05-11), RELEASED with the actual recovery (``maintenance.downtime.release``) or CANCELLED
  (reason). The machine is DOWN while an OPEN downtime has started, IN_SERVICE otherwise. Planning never
  edits these rows (C-195); the outbox events ``maintenance.downtime.*`` announce them (repair trigger
  DOWNTIME).

Every write: one unit of work, ``expected_version`` on changes (412), audit + catalogued outbox event (ids /
codes only - never a reason text or a slot count).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.engineering.opc_models import ResourceClass
from platform_core.planning.common import CODE_PATTERN
from platform_core.planning.machines import DOWNTIME, MACHINE
from platform_core.planning.p5common import (
    authorize,
    authorize_line,
    aware,
    check_version,
    edge5,
    lock,
    not_same,
    reason5,
    record5,
    text5,
    uuid5_of,
)
from platform_core.planning.refusals import R5, refuse
from platform_core.resources.models import LineInstance

from .models import Downtime, DowntimeKind, DowntimeStatus, Machine, MachineStatus

READ: Final = "maintenance.machine.read"
MANAGE: Final = "maintenance.machine.manage"
APPROVE: Final = "maintenance.machine.approve"
DOWNTIME_RECORD: Final = "maintenance.downtime.record"
DOWNTIME_RELEASE: Final = "maintenance.downtime.release"
MACHINE_RES: Final = "maintenance.machine"
DOWNTIME_RES: Final = "maintenance.downtime"
MAX_SLOTS: Final = 32767  # smallint column; the business value comes from the approver
_CODE_RE: Final = re.compile(CODE_PATTERN)
UNSET: Final = object()


def _m_payload(m: Machine) -> dict[str, Any]:
    return {"id": str(m.pk), "status": m.status}


def _d_payload(d: Downtime) -> dict[str, Any]:
    return {"id": str(d.pk), "machine_id": str(d.machine_id), "kind": d.kind, "status": d.status}


def _line(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    lid = uuid5_of(value, field="home_line_id")
    if not LineInstance.objects.filter(pk=lid).exists():
        refuse(R5.INVALID, field="home_line_id")
    return lid


def _slots(value: Any, *, field: str = "slots_proposed") -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_SLOTS:
        refuse(R5.INVALID, field=field)
    return value


def _used_in_future(machine_id: uuid.UUID, *, above_slot: int = 0) -> bool:
    """Does the COMMITTED schedule use the machine after now (in a slot above ``above_slot``)?"""
    from platform_core.planning.models import CommittedAllocation, ScheduleStatus

    return CommittedAllocation.objects.filter(
        schedule_version__status=ScheduleStatus.COMMITTED,
        resource_kind="MACHINE",
        resource_id=machine_id,
        slot_no__gt=above_slot,
        end_at__gt=db_now(),
    ).exists()


# ------------------------------------------------------------------------------------------- machines
def register_machine(
    caller: Caller,
    *,
    code: str,
    title_fa: str,
    resource_class_id: Any,
    shared: bool,
    home_line_id: Any = None,
    slots_proposed: Any = None,
    request_id: uuid.UUID | None = None,
) -> Machine:
    authorize(caller, MANAGE)
    c = text5(code, field="code", max_len=32, required=True)
    if not _CODE_RE.fullmatch(c):
        refuse(R5.INVALID, field="code")
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    if not isinstance(shared, bool):
        refuse(R5.INVALID, field="shared")
    slots = _slots(slots_proposed)
    cid = uuid5_of(resource_class_id, field="resource_class_id")
    with unit_of_work(caller.context(request_id)) as uow:
        if Machine.objects.filter(code=c).exists():
            refuse(R5.INVALID, field="code", detail="the machine code is taken")
        if not ResourceClass.objects.filter(pk=cid, kind="MACHINE_CLASS").exists():
            refuse(R5.INVALID, field="resource_class_id", detail="a resource class of kind MACHINE_CLASS")
        m = Machine.objects.create(
            code=c,
            title_fa=title,
            resource_class_id=cid,
            home_line_id=_line(home_line_id),
            shared=shared,
            slots_proposed=slots,
            slots_proposed_by_id=caller.user_id if slots is not None else None,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        m.refresh_from_db()
        record5(uow, resource=MACHINE_RES, verb="register", event="registered", obj=m, payload=_m_payload(m))
    return m


def update_machine(
    caller: Caller,
    machine_id: uuid.UUID,
    *,
    expected_version: int,
    title_fa: Any = UNSET,
    home_line_id: Any = UNSET,
    shared: Any = UNSET,
    slots_proposed: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> Machine:
    """A new slot proposal clears the approved count (capacity 1 until approved again, C-179)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(Machine, machine_id)
        check_version(m, expected_version)
        if m.status == MachineStatus.RETIRED:
            refuse(R5.STATE_NOT_ALLOWED, field="status", detail="a retired machine is not changed")
        values: dict[str, Any] = {}
        if title_fa is not UNSET:
            values["title_fa"] = text5(title_fa, field="title_fa", max_len=200, required=True)
        if home_line_id is not UNSET:
            values["home_line_id"] = _line(home_line_id)
        if shared is not UNSET:
            if not isinstance(shared, bool):
                refuse(R5.INVALID, field="shared")
            values["shared"] = shared
        if slots_proposed is not UNSET and slots_proposed != m.slots_proposed:
            slots = _slots(slots_proposed)
            if m.slots_approved is not None and _used_in_future(m.pk, above_slot=1):
                refuse(R5.MACHINE_IN_COMMITTED_SCHEDULE, field="slots_proposed")
            values.update(
                slots_proposed=slots,
                slots_proposed_by_id=caller.user_id if slots is not None else None,
                slots_approved=None,
                slots_approved_by_id=None,
                slots_approved_at=None,
            )
        before = _m_payload(m)
        Machine.objects.filter(pk=m.pk).update(updated_by_id=caller.user_id, updated_at=Now(), **values)
        m.refresh_from_db()
        record5(
            uow,
            resource=MACHINE_RES,
            verb="update",
            event="changed",
            obj=m,
            payload=_m_payload(m),
            before=before,
            after={"fields": sorted(values)},
        )
    return m


def approve_machine_slots(
    caller: Caller,
    machine_id: uuid.UUID,
    *,
    expected_version: int,
    slots: int,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> Machine:
    """Approves the PROPOSED count as given (``slots`` must equal the proposal; approver != proposer)."""
    authorize(caller, APPROVE)
    n = _slots(slots, field="slots")
    text = text5(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(Machine, machine_id)
        check_version(m, expected_version)
        if m.status == MachineStatus.RETIRED:
            refuse(R5.STATE_NOT_ALLOWED, field="status")
        if m.slots_proposed is None or n != m.slots_proposed:
            refuse(R5.INVALID, field="slots", detail="the approved count is the proposed count")
        not_same(caller, m.slots_proposed_by_id, R5.APPROVER_IS_MAKER, field="slots")
        if n < (m.slots_approved or 1) and _used_in_future(m.pk, above_slot=n):
            refuse(R5.MACHINE_IN_COMMITTED_SCHEDULE, field="slots")
        Machine.objects.filter(pk=m.pk).update(
            slots_approved=n,
            slots_approved_by_id=caller.user_id,
            slots_approved_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        m.refresh_from_db()
        record5(
            uow,
            resource=MACHINE_RES,
            verb="approve_slots",
            event="slots_approved",
            obj=m,
            payload=_m_payload(m),
            reason=text,
        )
    return m


def retire_machine(
    caller: Caller,
    machine_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> Machine:
    authorize(caller, MANAGE)
    why = reason5(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        m = lock(Machine, machine_id)
        check_version(m, expected_version)
        edge5(MACHINE, m.status, MachineStatus.RETIRED)
        if _used_in_future(m.pk):
            refuse(R5.MACHINE_IN_COMMITTED_SCHEDULE, field="status")
        Machine.objects.filter(pk=m.pk).update(
            status=MachineStatus.RETIRED, updated_by_id=caller.user_id, updated_at=Now()
        )
        m.refresh_from_db()
        record5(
            uow,
            resource=MACHINE_RES,
            verb="retire",
            event="retired",
            obj=m,
            payload=_m_payload(m),
            reason=why,
        )
    return m


# ------------------------------------------------------------------------------------------- downtime
def _sync_status(uow: UnitOfWork, caller: Caller, machine_id: uuid.UUID) -> None:
    """DOWN while an OPEN downtime has started, IN_SERVICE otherwise (never touches a RETIRED machine)."""
    m = Machine.objects.get(pk=machine_id)
    if m.status == MachineStatus.RETIRED:
        return
    down = Downtime.objects.filter(
        machine_id=machine_id, status=DowntimeStatus.OPEN, start_at__lte=db_now()
    ).exists()
    target = MachineStatus.DOWN if down else MachineStatus.IN_SERVICE
    if target != m.status:
        before = _m_payload(m)
        Machine.objects.filter(pk=m.pk).update(status=target, updated_by_id=caller.user_id, updated_at=Now())
        m.refresh_from_db()
        record5(
            uow,
            resource=MACHINE_RES,
            verb="status_from_downtime",
            event="changed",
            obj=m,
            payload=_m_payload(m),
            before=before,
            after={"fields": ["status"]},
        )


def _machine_line(machine_id: Any) -> uuid.UUID | None:
    return Machine.objects.filter(pk=machine_id).values_list("home_line_id", flat=True).first()


def record_downtime(
    caller: Caller,
    *,
    machine_id: Any,
    kind: str,
    reason_text: str,
    start_at: dt.datetime,
    estimated_recovery_at: dt.datetime | None = None,
    request_id: uuid.UUID | None = None,
) -> Downtime:
    mid = uuid5_of(machine_id, field="machine_id")
    authorize_line(caller, DOWNTIME_RECORD, _machine_line(mid))
    if kind not in DowntimeKind.values:
        refuse(R5.INVALID, field="kind")
    why = reason5(reason_text, field="reason_text")
    s = aware(start_at, field="start_at")
    e = aware(estimated_recovery_at, field="estimated_recovery_at") if estimated_recovery_at else None
    if e is not None and not s < e:
        refuse(R5.INTERVAL_INVALID, field="estimated_recovery_at")
    with unit_of_work(caller.context(request_id)) as uow:
        m = Machine.objects.select_for_update().filter(pk=mid).first()
        if m is None:
            refuse(R5.INVALID, field="machine_id")
        authorize_line(caller, DOWNTIME_RECORD, m.home_line_id)  # REV-0537: scope of the locked row
        if m.status == MachineStatus.RETIRED:
            refuse(R5.STATE_NOT_ALLOWED, field="machine_id", detail="a retired machine has no downtime")
        d = Downtime.objects.create(
            machine=m,
            kind=kind,
            reason_text=why,
            start_at=s,
            estimated_recovery_at=e,
            recorded_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        d.refresh_from_db()
        record5(uow, resource=DOWNTIME_RES, verb="record", event="recorded", obj=d, payload=_d_payload(d))
        _sync_status(uow, caller, m.pk)
    return d


def _open_downtime(downtime_id: uuid.UUID, expected_version: int) -> Downtime:
    d = lock(Downtime, downtime_id)
    check_version(d, expected_version)
    if d.status != DowntimeStatus.OPEN:
        refuse(R5.STATE_NOT_ALLOWED, field="status", detail="only an OPEN downtime changes")
    return d


def update_downtime(
    caller: Caller,
    downtime_id: uuid.UUID,
    *,
    expected_version: int,
    estimated_recovery_at: Any = UNSET,
    reason_text: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> Downtime:
    authorize_line(caller, DOWNTIME_RECORD, _machine_line(_machine_of(downtime_id)))
    with unit_of_work(caller.context(request_id)) as uow:
        machine_id = _machine_of(downtime_id)
        if machine_id is not None:
            # REV-0537: the line scope is checked again on the locked machine row
            authorize_line(caller, DOWNTIME_RECORD, lock(Machine, machine_id).home_line_id)
        d = _open_downtime(downtime_id, expected_version)
        values: dict[str, Any] = {}
        if estimated_recovery_at is not UNSET:
            e = (
                aware(estimated_recovery_at, field="estimated_recovery_at")
                if estimated_recovery_at is not None
                else None
            )
            if e is not None and not d.start_at < e:
                refuse(R5.INTERVAL_INVALID, field="estimated_recovery_at")
            values["estimated_recovery_at"] = e
        if reason_text is not UNSET:
            values["reason_text"] = reason5(reason_text, field="reason_text")
        Downtime.objects.filter(pk=d.pk).update(updated_by_id=caller.user_id, updated_at=Now(), **values)
        d.refresh_from_db()
        record5(
            uow,
            resource=DOWNTIME_RES,
            verb="update",
            event="changed",
            obj=d,
            payload=_d_payload(d),
            after={"fields": sorted(values)},
        )
    return d


def _machine_of(downtime_id: uuid.UUID) -> uuid.UUID | None:
    return Downtime.objects.filter(pk=downtime_id).values_list("machine_id", flat=True).first()


def release_downtime(
    caller: Caller,
    downtime_id: uuid.UUID,
    *,
    expected_version: int,
    actual_recovery_at: dt.datetime,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> Downtime:
    """OPEN -> RELEASED: the machine is released to production at ``actual_recovery_at`` (>= start)."""
    authorize_line(caller, DOWNTIME_RELEASE, _machine_line(_machine_of(downtime_id)))
    at = aware(actual_recovery_at, field="actual_recovery_at")
    text = text5(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        machine_id = _machine_of(downtime_id)
        if machine_id is not None:
            # REV-0537: the line scope is checked again on the locked machine row
            authorize_line(caller, DOWNTIME_RELEASE, lock(Machine, machine_id).home_line_id)
        d = _open_downtime(downtime_id, expected_version)
        edge5(DOWNTIME, d.status, DowntimeStatus.RELEASED)
        if at < d.start_at:
            refuse(R5.INTERVAL_INVALID, field="actual_recovery_at", detail="recovery is not before the start")
        if at > db_now():
            refuse(R5.INVALID, field="actual_recovery_at", detail="a machine is released when it runs again")
        Downtime.objects.filter(pk=d.pk).update(
            status=DowntimeStatus.RELEASED,
            actual_recovery_at=at,
            released_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        d.refresh_from_db()
        record5(
            uow,
            resource=DOWNTIME_RES,
            verb="release",
            event="released",
            obj=d,
            payload=_d_payload(d),
            reason=text,
        )
        _sync_status(uow, caller, d.machine_id)
    return d


def cancel_downtime(
    caller: Caller,
    downtime_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> Downtime:
    authorize_line(caller, DOWNTIME_RECORD, _machine_line(_machine_of(downtime_id)))
    why = reason5(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        machine_id = _machine_of(downtime_id)
        if machine_id is not None:
            # REV-0537: the line scope is checked again on the locked machine row
            authorize_line(caller, DOWNTIME_RECORD, lock(Machine, machine_id).home_line_id)
        d = _open_downtime(downtime_id, expected_version)
        edge5(DOWNTIME, d.status, DowntimeStatus.CANCELLED)
        Downtime.objects.filter(pk=d.pk).update(
            status=DowntimeStatus.CANCELLED, cancel_reason=why, updated_by_id=caller.user_id, updated_at=Now()
        )
        d.refresh_from_db()
        record5(
            uow,
            resource=DOWNTIME_RES,
            verb="cancel",
            event="cancelled",
            obj=d,
            payload=_d_payload(d),
            reason=why,
        )
        _sync_status(uow, caller, d.machine_id)
    return d


__all__ = [
    "APPROVE",
    "DOWNTIME_RECORD",
    "DOWNTIME_RELEASE",
    "MANAGE",
    "READ",
    "UNSET",
    "approve_machine_slots",
    "cancel_downtime",
    "record_downtime",
    "register_machine",
    "release_downtime",
    "retire_machine",
    "update_downtime",
    "update_machine",
]
