"""Standard-cost estimates (PHASE_10 / 10.3; discovery 6.2, FIN-01, INV-10-03 .. -06).

``create_estimate`` reads the approved BOM and OPC revision, the published time standards, and the rates and
prices decided for ``as_of``, calculates (``pure.calculate``) and stores estimate and lines in one
transaction. An estimate with a missing input is INCOMPLETE and therefore cannot be reviewed or issued.

The inputs are read in ``estimate_inputs``. A standard that engineering flagged for revalidation is named by
its line, but its minutes are not used: ``TIME_STANDARD_MISSING``. An outdated estimate is not reviewed
(``outdated``).

P10-D16 (a), PROVISIONAL: the owner reviews an estimate whose amounts are hidden from the finance manager, the
finance manager every other one (``views.review_by``, the answer of the read too). It is asked again under the
lock of the review and before the state of the estimate, so whoever may not review it learns nothing else.
The role that gives the permission decides: with both roles somebody may review both, but never his own. The
owner needs the fresh MFA that shows him the amounts (``hr.payroll.read``), checked at the same place, so
somebody else gets his refusal and is not asked for one.

The quantity is whole: the output unit is an order unit, and those (PIECE, PAIR; DEC-058) are counted. Whether
a result fits is decided by ``pure.check_limits`` without any rate or price (REV-1041).
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller, require_step_up
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import (
    OpcRevision,
)
from platform_core.product_identity.models import StyleRevision

from . import machines, policy
from .access import PAYROLL, restricted_runs, reviewer_kinds
from .access import REVIEW as REVIEW
from .estimate_inputs import collect_inputs
from .models import (
    Completeness,
    Estimate,
    EstimateLine,
    EstimateStatus,
)
from .outdated import require_current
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
    today,
    write,
)
from .policy import ReviewBy
from .pure import (
    MAX_QUANTITY,
    OutOfRange,
    calculate,
)
from .refusals import R10, refuse
from .views import review_by

MANAGE: Final = "costing.estimate.manage"
ESTIMATE: Final = "costing.estimate"
_DECIDED: Final = (RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED)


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
                estimated_time=ln.estimated_time,
                opc_operation_id=ln.operation_id,
                style_time_group_id=ln.time_group,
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


def _right_reviewer(caller: Caller, est: Estimate) -> None:
    """The refusals name the other reviewer and never why: which rate or person is the reason stays hidden."""
    needed = review_by(est.pk in restricted_runs([est.pk]))
    if needed in reviewer_kinds(caller):
        if needed == ReviewBy.OWNER:
            require_step_up(caller, PAYROLL)  # without it he does not see the amounts either (REV-1461)
        return
    if needed == ReviewBy.OWNER:
        refuse(R10.ESTIMATE_REVIEW_BY_OWNER, detail="the owner reviews this estimate")
    refuse(R10.ESTIMATE_REVIEW_BY_FINANCE, detail="the finance manager reviews this estimate")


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
        _right_reviewer(caller, est)
        edge(machines.ESTIMATE, est.status, EstimateStatus.REVIEWED)
        if est.completeness != Completeness.COMPLETE:
            refuse(R10.ESTIMATE_INCOMPLETE, field="completeness")
        require_current(est, today())  # an offer could not use it any more (P10-D13)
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
