"""Reads the facts of a start (discovery 8.1) for ``start.start_check``. Nothing is judged here: a fact that
cannot be read is given as ``None`` / UNKNOWN, and that stops the start.

* Skill: every person needs every skill class the operation asks for; the worst answer counts.
* Tool: a die, jig or cliche revision needs as many usable copies as the operation asks for, AVAILABLE or
  ISSUED to this serial. A tool kind without a revision (a last, for example) has no copies in the system:
  not known.
* Machine: of the class asked for, in service, without an open stop.
* Handover: work that came from another line was counted and accepted by this one.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Collection
from typing import Final

from django.db.models import Q, QuerySet

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engineering.models import PackageStatus, TechnicalPackage
from platform_core.engineering.opc_models import OpcResourceRequirement, ResourceKind
from platform_core.maintenance.models import Downtime, DowntimeStatus, Machine, MachineStatus
from platform_core.planning.calendar_windows import local_day
from platform_core.planning.models import OperationInstance
from platform_core.toolroom.models import ToolCondition, ToolInstance
from platform_core.workforce.models import SkillLevel, SkillStatus, SkillValidity

from . import ports
from .book import BatchKind
from .handed import handed_left
from .models import BatchOperation
from .p7common import serial_live
from .refusals import R7, refuse
from .start import Skill, StartFacts
from .status import OrderState
from .store import Store

_WORST: Final = (Skill.REVOKED, Skill.EXPIRED, Skill.LEARNER, Skill.NO_RECORD, Skill.VALID)


def _in_force(rows: QuerySet[SkillValidity], today: dt.date) -> QuerySet[SkillValidity]:
    ends = Q(valid_to__isnull=True) | Q(valid_to__gt=today)
    return rows.filter(ends, status=SkillStatus.APPROVED, valid_from__lte=today)


def _skill_of(member_id: uuid.UUID, class_id: uuid.UUID) -> Skill:
    today = local_day(db_now())
    rows = SkillValidity.objects.filter(
        member_id=member_id, resource_class_id=class_id, valid_from__lte=today
    )
    levels = set(_in_force(rows, today).values_list("skill_status", flat=True))
    if SkillLevel.TRAINED in levels:
        return Skill.VALID
    if levels:
        return Skill.LEARNER
    old = set(rows.values_list("status", flat=True))
    if SkillStatus.REVOKED in old:
        return Skill.REVOKED
    if old & {SkillStatus.EXPIRED, SkillStatus.APPROVED}:
        return Skill.EXPIRED
    return Skill.NO_RECORD


def _skill(members: Collection[uuid.UUID], classes: Collection[uuid.UUID]) -> Skill:
    if not classes:
        return Skill.NOT_REQUIRED
    found = {_skill_of(p, c) for p in members for c in classes} or {Skill.NO_RECORD}
    return next(s for s in _WORST if s in found)


def skilled(members: Collection[uuid.UUID], classes: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """Those of the people whom the skills of an operation do not stop: :data:`Skill.VALID` in every class."""
    rows = SkillValidity.objects.filter(member_id__in=members, resource_class_id__in=classes)
    valid = _in_force(rows, local_day(db_now())).filter(skill_status=SkillLevel.TRAINED)
    held = set(valid.values_list("member_id", "resource_class_id"))
    return {p for p in members if all((p, c) in held for c in classes)}


def _tool(need: OpcResourceRequirement, serial_id: uuid.UUID) -> bool | None:
    of = {
        "die_id": need.die_revision and need.die_revision.die_id,
        "jig_id": need.jig_revision and need.jig_revision.jig_id,
        "cliche_id": need.cliche_revision and need.cliche_revision.cliche_id,
    }
    named = {k: v for k, v in of.items() if v is not None}
    if not named:
        return None
    usable = Q(condition=ToolCondition.AVAILABLE) | Q(
        condition=ToolCondition.ISSUED, issued_to_serial_id=serial_id
    )
    return ToolInstance.objects.filter(usable, **named).count() >= need.quantity


def _machine(machine: Machine | None, classes: Collection[uuid.UUID]) -> bool | None:
    if machine is None:
        return True if not classes else None
    if set(classes) - {machine.resource_class_id}:
        return None  # several machines at once: only one is named
    stopped = Downtime.objects.filter(machine=machine, status=DowntimeStatus.OPEN, start_at__lte=db_now())
    if machine.status != MachineStatus.IN_SERVICE:
        return False
    return not stopped.exists()


def _received(s: Store, i: int, row: BatchOperation, *, rework: bool) -> bool:
    """Rework is done on units that are here already."""
    left = handed_left(s, i, row)
    return rework or left is None or left > 0


def _planned(serial_id: uuid.UUID, opc_operation_id: uuid.UUID) -> bool:
    return OperationInstance.objects.filter(
        serial_id=serial_id, opc_operation_id=opc_operation_id, schedule_version__status="COMMITTED"
    ).exists()


def required_classes(opc_operation_id: uuid.UUID, kind: str) -> set[uuid.UUID]:
    rows = OpcResourceRequirement.objects.filter(operation_id=opc_operation_id, resource_class__kind=kind)
    return set(rows.values_list("resource_class_id", flat=True))


def read_start_facts(
    caller: Caller,
    s: Store,
    row: BatchOperation,
    *,
    members: Collection[uuid.UUID],
    machine: Machine | None,
    rework: int | None = None,
) -> StartFacts:
    """``rework``: number of the rework order in the book, for work on its units."""
    i, o = s.place(row.pk)
    b, serial = s.book.batches[i], s.order.serial_id
    machines = required_classes(o, ResourceKind.MACHINE_CLASS)
    if machines and machine is None:
        refuse(R7.REQUIRED, field="machine_id", detail="the operation needs a machine")
    if machines and machine is not None and machine.resource_class_id not in machines:
        refuse(R7.INVALID, field="machine_id", detail="not a machine of the class the operation needs")
    if rework is not None:
        waiting = s.book.reworks[rework].open_qty
    elif not row.is_counted:
        waiting = 1  # SETUP: time without pieces
    else:
        waiting = b.input_limit(o) - b.intake(o)
    needs = OpcResourceRequirement.objects.select_related("die_revision", "jig_revision", "cliche_revision")
    tools = needs.filter(operation_id=o).filter(
        Q(resource_class__kind=ResourceKind.TOOL_KIND)
        | Q(die_revision__isnull=False)
        | Q(jig_revision__isnull=False)
        | Q(cliche_revision__isnull=False)
    )
    batch_id, package = row.work_batch_id, s.order.technical_package_id
    material = ports.material_states([batch_id])[batch_id]
    return StartFacts(
        order_state=OrderState(s.order.status),
        returned_goods=b.kind == BatchKind.RETURNED_GOODS,
        serial_live=serial_live(serial),
        package_released=package is not None
        and TechnicalPackage.objects.filter(pk=package, status=PackageStatus.RELEASED).exists(),
        units_waiting=waiting,
        tools_ready=[_tool(t, serial) for t in tools],
        machine_up=_machine(machine, machines),
        batch_hold=ports.batch_hold(caller, batch_id),
        lot_holds=ports.lot_holds(caller, [material])(material),
        material_accepted=material.accepted,
        delivery_uncounted=material.uncounted,
        transfer_received=_received(s, i, row, rework=rework is not None),
        skill=_skill(members, required_classes(o, ResourceKind.SKILL)),
        plan_committed=_planned(serial, o),
    )
