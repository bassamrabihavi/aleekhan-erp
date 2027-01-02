"""What an estimate is calculated from: the rows of a BOM and an OPC revision, the published standards, and
the rates and prices in force on one day, in the shape of ``pure.CostInputs``. Read by ``estimates`` (to
calculate) and ``outdated`` (to compare with today).

A published standard is found as in ``time_standards.find_for_operation``, which planning uses too: exactly
one for the operation, otherwise none; and when nothing at all is published for it, that of another style
which may stand in through an approved style time group (signed DEC-011, item 6). One that starts after
``as_of`` (day in Tehran) does not count. The day a group was approved is not compared with ``as_of``, like
that of BOM and OPC.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any, Final

from django.db import models

from platform_core.engineering.bom_aggregate import LineIn, NodeIn
from platform_core.engineering.bom_models import BomLine, BomNode, BomRevision, LineResolution, WasteSource
from platform_core.engineering.opc_models import (
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    ResourceKind,
)
from platform_core.engineering.time_groups import find_reusable
from platform_core.engineering.time_models import StandardBasis, StandardStatus, TimeStandard
from platform_core.material.models import ConversionStatus, MaterialUom, MaterialUomConversion
from platform_core.material.units import Factor
from platform_core.product_identity.jalali import TEHRAN

from . import policy
from .models import MaterialPriceRevision, PeriodStatus, RateKind, RateRevision
from .pure import CostInputs, MaterialIn, OperationIn, PriceIn, RateIn, StandardIn

IN_FORCE: Final = (PeriodStatus.APPROVED, PeriodStatus.SUPERSEDED)


def _materials(bom: BomRevision) -> tuple[list[NodeIn], list[MaterialIn]]:
    nodes = [
        NodeIn(n.pk, n.parent_node_id, n.qty_per_parent) for n in BomNode.objects.filter(bom_revision=bom)
    ]
    lines = [
        MaterialIn(
            LineIn(
                ln.pk,
                ln.node_id,
                str(ln.material_id) if ln.resolution == LineResolution.RESOLVED else None,
                _text(ln.colour_id),
                _text(ln.finish_id),
                ln.qty_uom_id,
                ln.net_qty,
                None if ln.waste_source == WasteSource.UNKNOWN else ln.waste_rate,
            ),
            bom.revision_no,
            ln.alternative_set_label,
        )
        for ln in BomLine.objects.filter(bom_revision=bom)
    ]
    return nodes, lines


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _operations(opc: OpcRevision, as_of: dt.date) -> list[OperationIn]:
    published: dict[uuid.UUID, list[TimeStandard]] = defaultdict(list)
    for s in TimeStandard.objects.filter(
        style_revision_id=opc.style_revision_id,
        opc_operation__opc_revision=opc,
        status=StandardStatus.PUBLISHED,
    ):
        published[s.opc_operation_id].append(s)
    classes: dict[tuple[uuid.UUID, str], list[uuid.UUID]] = defaultdict(list)
    for r in OpcResourceRequirement.objects.filter(opc_revision=opc).select_related("resource_class"):
        # the calculation only asks whether it is one or more: two stand for any larger number
        classes[r.operation_id, r.resource_class.kind].extend([r.resource_class_id] * min(r.quantity, 2))

    def started(s: TimeStandard) -> bool:
        assert s.effective_from_utc is not None  # ck_engineering_time_standard_published_by_other
        return s.effective_from_utc.astimezone(TEHRAN).date() <= as_of

    counting = {op_id: [s for s in found if started(s)] for op_id, found in published.items()}

    def standard(op_id: uuid.UUID) -> StandardIn | None:
        found, group = counting.get(op_id, []), None
        if op_id not in published:  # an own one that starts later, or several, leave no room for a group
            reused = find_reusable(style_revision_id=opc.style_revision_id, opc_operation_id=op_id)
            if reused is not None and started(reused[0]):
                found, group = [reused[0]], reused[1].style_time_group_id
        if len(found) != 1:  # none, or several methods and nothing says which one counts
            return None
        s = found[0]
        return StandardIn(
            s.pk,
            s.revision_no,
            s.output_uom_id,
            s.std_person_min_per_unit,
            s.std_machine_min_per_unit,
            s.setup_person_min_per_batch,
            s.setup_machine_min_per_batch,
            s.wait_calendar_min,
            s.revalidation_required,
            s.basis == StandardBasis.ESTIMATE,
            group,
        )

    return [
        OperationIn(
            o.pk,
            o.op_kind,
            standard(o.pk),
            tuple(classes[o.pk, ResourceKind.SKILL]),
            tuple(classes[o.pk, ResourceKind.MACHINE_CLASS]),
            o.min_persons,
            o.optional,
            o.alternative_group,
            len(counting.get(o.pk, [])) > 1,
        )
        for o in OpcOperation.objects.filter(opc_revision=opc)
    ]


def collect_inputs(bom: BomRevision, opc: OpcRevision, *, quantity: Decimal, as_of: dt.date) -> CostInputs:
    nodes, materials = _materials(bom)
    operations = _operations(opc, as_of)
    in_force = (
        models.Q(status__in=IN_FORCE, effective_from__lte=as_of)
        & (models.Q(effective_to__isnull=True) | models.Q(effective_to__gt=as_of))
    )  # fmt: skip
    material_ids = {uuid.UUID(m.line.material_key) for m in materials if m.line.material_key}
    class_ids = {c for o in operations for c in (*o.skill_classes, *o.machine_classes)}
    return CostInputs(
        style_revision_id=bom.style_revision_id,
        bom_revision_id=bom.pk,
        opc_revision_id=opc.pk,
        output_unit=opc.output_uom_id,
        quantity=quantity,
        as_of=as_of,
        nodes=nodes,
        materials=materials,
        operations=operations,
        prices=[
            PriceIn(
                p.pk,
                str(p.material_id),
                p.uom_id,
                p.amount_rial,
                p.effective_from,
                p.effective_to,
                p.valid_until,
            )
            for p in MaterialPriceRevision.objects.filter(in_force, material_id__in=material_ids)
        ],
        rates=[
            RateIn(
                r.pk,
                r.card.kind,
                r.card.resource_class_id,
                r.amount_rial,
                r.effective_from,
                r.effective_to,
                r.card_id,
                r.revision_no,
            )
            for r in RateRevision.objects.filter(
                in_force,
                models.Q(card__resource_class_id__in=class_ids)
                | models.Q(card__kind=RateKind.OVERHEAD, card__overhead_driver=policy.OVERHEAD_DRIVER),
            ).select_related("card")
        ],
        units=dict(MaterialUom.objects.values_list("code", "unit_group")),
        factors=[
            Factor(c.from_uom_id, c.to_uom_id, c.factor, c.material_id)
            for c in MaterialUomConversion.objects.filter(status=ConversionStatus.APPROVED).filter(
                models.Q(material__isnull=True) | models.Q(material_id__in=material_ids)
            )
        ],
    )
