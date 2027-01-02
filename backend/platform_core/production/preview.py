"""What stops a start **now**, for many operations at once (``start_blockers``, ``start_warnings`` of the
contract).

The judge is the same ``start.start_check``. What depends on the person or the machine (skill, machine stop)
is not known before somebody starts, so it is left out here and checked by the start itself."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from django.db.models import F, Q

from platform_core.authz.policy import Caller
from platform_core.engineering.models import PackageStatus
from platform_core.engineering.opc_models import OpcResourceRequirement, ResourceKind
from platform_core.product_identity.models import SerialStatus
from platform_core.toolroom.models import ToolCondition, ToolInstance

from . import ports
from .book import BatchKind
from .figures import OpFigures, operation_figures
from .handed import counted
from .models import BatchLink, BatchOperation, BatchRouteEdge
from .p7common import policy_in_force
from .refusals import R7
from .start import Skill, StartFacts, start_check
from .status import OrderState

type Figures = Mapping[uuid.UUID, OpFigures]
_TOOLS = ("die", "jig", "cliche")


def _tools(ops: Sequence[BatchOperation]) -> dict[uuid.UUID, list[bool | None]]:
    """Batch operation -> is each tool it needs usable (as ``facts._tool``)."""
    needs = OpcResourceRequirement.objects.filter(
        operation_id__in={o.opc_operation_id for o in ops}
    ).select_related("die_revision", "jig_revision", "cliche_revision", "resource_class")
    wanted: dict[uuid.UUID, list[tuple[int, dict[str, uuid.UUID]]]] = defaultdict(list)
    for need in needs:
        named = {k: getattr(r, f"{k}_id") for k in _TOOLS if (r := getattr(need, f"{k}_revision"))}
        kind = need.resource_class.kind if need.resource_class else None
        if named or kind == ResourceKind.TOOL_KIND:
            wanted[need.operation_id].append((need.quantity, named))
    if not wanted:
        return {}
    used = {k: {n[k] for rows in wanted.values() for _, n in rows if k in n} for k in _TOOLS}
    of_kind = Q(die_id__in=used["die"]) | Q(jig_id__in=used["jig"]) | Q(cliche_id__in=used["cliche"])
    columns = ("die_id", "jig_id", "cliche_id", "condition", "issued_to_serial_id")
    usable_now = [ToolCondition.AVAILABLE, ToolCondition.ISSUED]
    rows = ToolInstance.objects.filter(of_kind, condition__in=usable_now).values_list(*columns)
    copies: list[dict[str, Any]] = [dict(zip(columns, r, strict=True)) for r in rows]

    def usable(quantity: int, named: dict[str, uuid.UUID], serial: uuid.UUID) -> bool | None:
        if not named:
            return None
        good = sum(
            all(c[f"{k}_id"] == v for k, v in named.items())
            and (c["condition"] == ToolCondition.AVAILABLE or c["issued_to_serial_id"] == serial)
            for c in copies
        )
        return bool(good >= quantity)

    return {
        o.pk: [usable(q, named, o.work_batch.serial_id) for q, named in wanted[o.opc_operation_id]]
        for o in ops
        if o.opc_operation_id in wanted
    }


def handed_over(ops: Sequence[BatchOperation]) -> dict[uuid.UUID, int]:
    """Units each operation may still take in of what its line counted and accepted, as
    ``handed.handed_left``; operations that nothing comes to from another line are left out."""
    senders: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    steps = BatchRouteEdge.objects.filter(successor__in=[o.pk for o in ops if o.line_id])
    crossing = steps.exclude(predecessor__line=F("successor__line")).filter(predecessor__line__isnull=False)
    for op, line in crossing.values_list("successor_id", "predecessor__line_id"):
        senders[op].add(line)
    if not senders:
        return {}
    orders = {o.work_batch.work_order_id for o in ops if o.pk in senders}
    family: dict[uuid.UUID, set[uuid.UUID]] = {}
    links = BatchLink.objects.filter(work_order_id__in=orders, kind__in=("SPLIT", "MERGE"))
    for a, b in links.values_list("source_batch_id", "target_batch_id"):
        joined = family.get(a, {a}) | family.get(b, {b})
        for x in joined:
            family[x] = joined
    batches = {o.work_batch_id for o in ops if o.pk in senders}
    related = {x for b in batches for x in family.get(b, {b})}
    came: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID], int] = defaultdict(int)
    for batch, frm, to, n in counted(related).values_list(
        "work_batch_id", "from_line_id", "to_line_id", "sets"
    ):
        came[batch, frm, to] += n
    place = dict[uuid.UUID, uuid.UUID | None](
        BatchOperation.objects.filter(work_batch_id__in=related).values_list("pk", "line_id")
    )
    used: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], int] = defaultdict(int)
    for f in operation_figures(related).values():
        used[f.work_batch_id, f.opc_operation_id, place[f.batch_operation_id]] += f.intake
    out = {}
    for o in ops:
        if o.pk in senders and o.line_id is not None:
            mine = family.get(o.work_batch_id, {o.work_batch_id})
            sets = min(sum(came[b, x, o.line_id] for b in mine) for x in senders[o.pk])
            taken = sum(used[b, o.opc_operation_id, o.line_id] for b in mine)
            out[o.pk] = sets * o.units_per_output - taken
    return out


@dataclass(frozen=True)
class Preview:
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]  # the work may start all the same


def start_blockers(
    caller: Caller, ops: Sequence[BatchOperation], figures: Figures
) -> dict[uuid.UUID, tuple[str, ...]]:
    return {o: p.blockers for o, p in previews(caller, ops, figures).items()}


def previews(caller: Caller, ops: Sequence[BatchOperation], figures: Figures) -> dict[uuid.UUID, Preview]:
    """The material of a whole page is read at once (REV-2150); Quality is asked once per batch and once per
    lot. Whether there is a committed plan is not looked up here, so that warning is missing.

    ``ops`` with ``work_batch__work_order__technical_package`` and ``work_batch__serial`` loaded;
    ``figures`` of the whole batches."""
    if not ops:
        return {}
    batches = {o.work_batch_id for o in ops}
    hold = {b: ports.batch_hold(caller, b) for b in batches}
    material = ports.material_states(batches)
    lots = ports.lot_holds(caller, material.values())
    tools, handed, policy = _tools(ops), handed_over(ops), policy_in_force()

    def of(o: BatchOperation) -> Preview:
        b, order = o.work_batch, o.work_batch.work_order
        if o.state == "SKIPPED" or b.status in ("CANCELLED", "MERGED"):
            return Preview((str(R7.STATE_NOT_ALLOWED),), ())
        figure, package = figures.get(o.pk), order.technical_package
        check = start_check(
            StartFacts(
                order_state=OrderState(order.status),
                returned_goods=b.batch_kind == BatchKind.RETURNED_GOODS,
                serial_live=b.serial.status != SerialStatus.CANCELLED,
                package_released=package is not None and package.status == PackageStatus.RELEASED,
                units_waiting=1 if figure is None else figure.ready,
                tools_ready=tools.get(o.pk, []),
                machine_up=True,
                batch_hold=hold[b.pk],
                lot_holds=lots(material[b.pk]),
                material_accepted=material[b.pk].accepted,
                delivery_uncounted=material[b.pk].uncounted,
                transfer_received=handed.get(o.pk, 1) > 0,
                skill=Skill.NOT_REQUIRED,
                plan_committed=True,
            ),
            policy,
        )
        first: list[Any] = [R7.OPERATION_HAS_NO_LINE] if o.line_id is None else []
        return Preview(tuple(str(r) for r in (*first, *check.blockers)), tuple(map(str, check.warnings)))

    return {o.pk: of(o) for o in ops}


def parallel_operations(ops: Collection[BatchOperation]) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Operations of the same section on another branch: they work on the same unit. ``ops``: of whole
    batches."""
    sections: dict[uuid.UUID, list[BatchOperation]] = defaultdict(list)
    for o in ops:
        if o.section_fork_id is not None and o.state != "SKIPPED":
            sections[o.section_fork_id].append(o)
    return {
        o.pk: [x.pk for x in rows if x.section_branch != o.section_branch]
        for rows in sections.values()
        for o in rows
    }
