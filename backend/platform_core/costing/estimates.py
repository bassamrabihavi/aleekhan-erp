"""Standard-cost estimates (PHASE_10 / 10.3; discovery 6.2, FIN-01, INV-10-03 .. -06).

``create_estimate`` reads the approved BOM and OPC revision, the published time standards, and the rates and
prices decided for ``as_of``, calculates (``pure.calculate``) and stores estimate and lines in one
transaction. While a component has no approved policy every estimate is INCOMPLETE and therefore cannot be
reviewed or issued.

A published standard is found as in ``time_standards.find_published``: exactly one for the operation,
otherwise none. One that starts after ``as_of`` (day in Tehran) does not count. One that engineering flagged
for revalidation is named by its line, but its minutes are not used: ``TIME_STANDARD_MISSING``.

The quantity is whole: the output unit is an order unit, and those (PIECE, PAIR; DEC-058) are counted. Whether
a result fits is decided by ``pure.check_limits`` without any rate or price (REV-1041).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any, Final

from django.db import models
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.bom_aggregate import LineIn, NodeIn
from platform_core.engineering.bom_models import BomLine, BomNode, BomRevision, LineResolution, WasteSource
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import (
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    ResourceKind,
)
from platform_core.engineering.time_models import StandardStatus, TimeStandard
from platform_core.material.models import ConversionStatus, MaterialUom, MaterialUomConversion
from platform_core.material.units import Factor
from platform_core.product_identity.jalali import TEHRAN
from platform_core.product_identity.models import StyleRevision

from . import machines, policy
from .models import (
    Completeness,
    Estimate,
    EstimateLine,
    EstimateStatus,
    MaterialPriceRevision,
    PeriodStatus,
    RateKind,
    RateRevision,
)
from .p10common import (
    authorize,
    check_version,
    day,
    decimal_in,
    document_no,
    edge,
    lock,
    not_maker,
    one,
    text,
    write,
)
from .pure import (
    MAX_QUANTITY,
    CostInputs,
    MaterialIn,
    OperationIn,
    OutOfRange,
    PriceIn,
    RateIn,
    StandardIn,
    calculate,
)
from .refusals import R10, refuse

MANAGE: Final = "costing.estimate.manage"
REVIEW: Final = "costing.estimate.review"
ESTIMATE: Final = "costing.estimate"
_DECIDED: Final = (RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED)
_IN_FORCE: Final = (PeriodStatus.APPROVED, PeriodStatus.SUPERSEDED)


# ---------------------------------------------------------------------------------------------- inputs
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
        assert s.effective_from_utc is not None  # ck_engineering_time_standard_published_by_other
        if s.effective_from_utc.astimezone(TEHRAN).date() <= as_of:
            published[s.opc_operation_id].append(s)
    classes: dict[tuple[uuid.UUID, str], list[uuid.UUID]] = defaultdict(list)
    for r in OpcResourceRequirement.objects.filter(opc_revision=opc).select_related("resource_class"):
        # the calculation only asks whether it is one or more: two stand for any larger number
        classes[r.operation_id, r.resource_class.kind].extend([r.resource_class_id] * min(r.quantity, 2))

    def standard(op_id: uuid.UUID) -> StandardIn | None:
        found = published.get(op_id, [])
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
            len(published.get(o.pk, [])) > 1,
        )
        for o in OpcOperation.objects.filter(opc_revision=opc)
    ]


def collect_inputs(bom: BomRevision, opc: OpcRevision, *, quantity: Decimal, as_of: dt.date) -> CostInputs:
    nodes, materials = _materials(bom)
    operations = _operations(opc, as_of)
    in_force = (
        models.Q(status__in=_IN_FORCE, effective_from__lte=as_of)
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


# ---------------------------------------------------------------------------------------------- use cases
def create_estimate(
    caller: Caller,
    *,
    style_revision_id: Any,
    bom_revision_id: Any,
    opc_revision_id: Any,
    quantity: Any,
    as_of: Any,
    request_id: uuid.UUID | None = None,
) -> Estimate:
    authorize(caller, MANAGE)
    qty = decimal_in(quantity, field="quantity", places=6, at_most=MAX_QUANTITY)
    if qty == 0 or qty % 1:
        refuse(R10.INVALID, field="quantity", detail="a whole number of pieces or pairs, greater than zero")
    on = day(as_of, field="as_of")
    with unit_of_work(caller.context(request_id)) as uow:
        style = one(StyleRevision.objects.all(), style_revision_id, field="style_revision_id")
        bom = one(
            BomRevision.objects.filter(style_revision=style, status__in=_DECIDED),
            bom_revision_id,
            field="bom_revision_id",
        )
        opc = one(
            OpcRevision.objects.filter(style_revision=style, status__in=_DECIDED),
            opc_revision_id,
            field="opc_revision_id",
        )
        try:
            result = calculate(
                collect_inputs(bom, opc, quantity=qty, as_of=on),
                policy.CURRENT,
                rule_version=policy.RULE_VERSION,
            )
            stored = [ln.stored_qty for ln in result.lines]
        except OutOfRange:  # only from check_limits: says nothing about a rate or price
            refuse(
                R10.INVALID,
                field="quantity",
                detail="the material quantities and minutes of this quantity are above the technical limit",
            )
        est = Estimate.objects.create(
            estimate_no=document_no("ES"),
            style_revision=style,
            bom_revision=bom,
            opc_revision=opc,
            quantity=qty,
            as_of=on,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        EstimateLine.objects.bulk_create(
            EstimateLine(
                estimate=est,
                line_no=n,
                component=ln.component,
                source_kind=ln.source_kind,
                source_id=ln.source_id,
                source_revision_no=ln.source_revision_no,
                input_qty=shown,
                input_unit=ln.input_unit,
                rate_revision_id=ln.rate_id,
                price_revision_id=ln.price_id,
                amount_rial=ln.amount,
                problem=ln.problem,
                created_by_id=caller.user_id,
            )
            for n, (ln, shown) in enumerate(zip(result.lines, stored, strict=True), 1)
        )
        Estimate.objects.filter(pk=est.pk).update(
            status=EstimateStatus.CALCULATED,
            completeness=Completeness.COMPLETE if result.complete else Completeness.INCOMPLETE,
            total_amount_rial=result.total,
            input_hash=result.input_hash,
            rule_version=policy.RULE_VERSION,
            updated_by_id=caller.user_id,
        )
        est.refresh_from_db()
        write(
            uow,
            ESTIMATE,
            "calculate",
            "calculated",
            est,
            style_revision_id=style.pk,
            bom_revision_id=bom.pk,
            opc_revision_id=opc.pk,
        )
    return est


def review_estimate(
    caller: Caller,
    estimate_id: uuid.UUID,
    *,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> Estimate:
    authorize(caller, REVIEW)
    why = text(note, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        est = lock(Estimate, estimate_id)
        check_version(est, expected_version)
        not_maker(caller, est.created_by_id)
        edge(machines.ESTIMATE, est.status, EstimateStatus.REVIEWED)
        if est.completeness != Completeness.COMPLETE:
            refuse(R10.ESTIMATE_INCOMPLETE, field="completeness")
        Estimate.objects.filter(pk=est.pk).update(
            status=EstimateStatus.REVIEWED,
            reviewed_by_id=caller.user_id,
            reviewed_at=Now(),
            review_note=why,
            updated_by_id=caller.user_id,
        )
        est.refresh_from_db()
        write(
            uow,
            ESTIMATE,
            "review",
            "reviewed",
            est,
            before=EstimateStatus.CALCULATED,
            style_revision_id=est.style_revision_id,
            bom_revision_id=est.bom_revision_id,
            opc_revision_id=est.opc_revision_id,
        )
    return est
