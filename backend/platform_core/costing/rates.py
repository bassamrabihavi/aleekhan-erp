"""Rate cards, rate revisions and material prices (PHASE_10 / 10.3; discovery 6.1, INV-10-01, -02, -16).

PROPOSED -> APPROVED -> SUPERSEDED, PROPOSED -> REJECTED. Approving ends the revision that is open on the
new start date, on that date, and approves the new one in one transaction; estimates keep the revision they
used. A revision that starts on or before the start of a decided one overlaps and is refused, so a wrong
approved amount is corrected from a later date.

* A **machine** and the **overhead** rate are typed in. There is one overhead card, with the one approved
  driver (``policy.OVERHEAD_DRIVER``); another driver is ``COSTING_METHOD_NOT_APPROVED``.
* A **labour** rate names a run of HR (``hr/labour_runs``) and is computed here from the records of the run,
  never typed (INV-10-16). When the rate is hidden, proposer and approver do not see the amount: they decide
  about the group, the day and the run. The answer says so with ``hidden_reason``.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Final

from django.db.models import Max, Q
from django.db.models.functions import Now
from django.views.decorators.debug import sensitive_variables

from platform_core.authz.policy import Caller
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.engineering.opc_models import ResourceClass, ResourceKind
from platform_core.hr import labour_runs
from platform_core.hr.models import LabourRateRun
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.planning.common import CODE_PATTERN
from platform_core.supply.material_models import Supplier

from . import machines, policy
from .models import (
    PERIOD_DECIDED,
    MaterialPriceRevision,
    PeriodStatus,
    PriceBasis,
    RateCard,
    RateKind,
    RateRevision,
    RateUnit,
)
from .p10common import (
    authorize,
    check_version,
    day,
    db_guard,
    decimal_in,
    edge,
    lock,
    not_maker,
    one,
    text,
    write,
)
from .pure import MAX_AMOUNT
from .refusals import R10, refuse

RATE_PROPOSE: Final = "costing.rate.propose"
RATE_APPROVE: Final = "costing.rate.approve"
PRICE_PROPOSE: Final = "costing.material_price.propose"
PRICE_APPROVE: Final = "costing.material_price.approve"
CARD: Final = "costing.rate_card"
RATE: Final = "costing.rate_revision"
PRICE: Final = "costing.material_price"
# kind -> (rate unit, kind of its resource class)
_KINDS: Final = {
    RateKind.LABOUR: (RateUnit.PER_PERSON_MINUTE, ResourceKind.SKILL),
    RateKind.MACHINE: (RateUnit.PER_MACHINE_MINUTE, ResourceKind.MACHINE_CLASS),
}


# ---------------------------------------------------------------------------------------------- cards
def create_rate_card(
    caller: Caller,
    *,
    code: Any,
    name_fa: Any,
    kind: Any,
    resource_class_id: Any = None,
    overhead_driver: Any = None,
    request_id: uuid.UUID | None = None,
) -> RateCard:
    authorize(caller, RATE_PROPOSE)
    code = text(code, field="code", max_len=32)
    if not re.fullmatch(CODE_PATTERN, code):
        refuse(R10.INVALID, field="code")
    name = text(name_fa, field="name_fa", max_len=128)
    if kind not in RateKind.values:
        refuse(R10.INVALID, field="kind")
    overhead = kind == RateKind.OVERHEAD
    if overhead:
        if overhead_driver is None:
            refuse(R10.REQUIRED, field="overhead_driver")
        if overhead_driver != policy.OVERHEAD_DRIVER:
            refuse(R10.COSTING_METHOD_NOT_APPROVED, field="overhead_driver", detail="not an approved driver")
        if resource_class_id is not None:
            refuse(R10.INVALID, field="resource_class_id", detail="an overhead card names no class")
    elif overhead_driver is not None:
        refuse(R10.INVALID, field="overhead_driver", detail="only an overhead card names a driver")
    elif resource_class_id is None:
        refuse(R10.REQUIRED, field="resource_class_id")
    with unit_of_work(caller.context(request_id)) as uow:
        cls, unit = None, RateUnit.PER_OVERHEAD_DRIVER_UNIT
        if not overhead:
            unit, class_kind = _KINDS[RateKind(kind)]
            cls = one(ResourceClass.objects.all(), resource_class_id, field="resource_class_id")
            if cls.kind != class_kind:
                refuse(R10.RATE_CLASS_MISMATCH, field="resource_class_id")
        with db_guard(field="code"):
            card = RateCard.objects.create(
                code=code,
                name_fa=name,
                kind=kind,
                rate_unit=unit,
                resource_class=cls,
                overhead_driver=overhead_driver,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        card.refresh_from_db()
        write(uow, CARD, "create", "created", card, resource_class_id=cls.pk if cls else None)
    return card


# ---------------------------------------------------------------------------------------------- proposals
@sensitive_variables("amount")
def propose_rate(
    caller: Caller,
    card_id: uuid.UUID,
    *,
    effective_from: Any,
    reason: Any,
    amount_rial: Any = None,
    labour_rate_run_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> RateRevision:
    authorize(caller, RATE_PROPOSE)
    start = day(effective_from, field="effective_from")
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id)) as uow:
        card = lock(RateCard, card_id)
        run = None
        if card.kind == RateKind.LABOUR:
            if amount_rial is not None:  # INV-10-16
                refuse(R10.INVALID, field="amount_rial", detail="a labour rate is never typed in")
            if labour_rate_run_id is None:
                refuse(R10.REQUIRED, field="labour_rate_run_id")
            run = one(LabourRateRun.objects.all(), labour_rate_run_id, field="labour_rate_run_id")
            if run.resource_class_id != card.resource_class_id:
                refuse(R10.RATE_CLASS_MISMATCH, field="labour_rate_run_id")
            amount = labour_runs.amount(run)
        else:
            if labour_rate_run_id is not None:
                refuse(R10.INVALID, field="labour_rate_run_id", detail="only a labour rate names a run")
            if card.kind == RateKind.OVERHEAD and card.overhead_driver != policy.OVERHEAD_DRIVER:
                refuse(R10.COSTING_METHOD_NOT_APPROVED, field="card_id", detail="not an approved driver")
            amount = decimal_in(amount_rial, field="amount_rial", places=4, at_most=MAX_AMOUNT)
        last = RateRevision.objects.filter(card=card).aggregate(m=Max("revision_no"))["m"] or 0
        rev = RateRevision.objects.create(
            card=card,
            revision_no=last + 1,
            amount_rial=amount,
            labour_rate_run=run,
            effective_from=start,
            reason=why,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        _write_period(uow, "propose", "proposed", rev)
    return rev


def propose_material_price(
    caller: Caller,
    *,
    material_id: Any,
    uom_id: Any,
    basis: Any,
    amount_rial: Any,
    effective_from: Any,
    reason: Any,
    valid_until: Any = None,
    supplier_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> MaterialPriceRevision:
    """``uom_id`` is the code of a material unit (the key of ``material_uom``)."""
    authorize(caller, PRICE_PROPOSE)
    if basis not in PriceBasis.values:
        refuse(R10.INVALID, field="basis")
    amount = decimal_in(amount_rial, field="amount_rial", places=4, at_most=MAX_AMOUNT)
    start = day(effective_from, field="effective_from")
    last_day = None if valid_until is None else day(valid_until, field="valid_until")
    if last_day is not None and last_day < start:
        refuse(R10.INVALID, field="valid_until", detail="the last valid day is before the first one")
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id)) as uow:
        material = one(MaterialItem.objects.all(), material_id, field="material_id")
        lock(MaterialItem, material.pk)
        uom_id = text(uom_id, field="uom_id", max_len=16)
        if not MaterialUom.objects.filter(pk=uom_id).exists():
            refuse(R10.INVALID, field="uom_id", detail="unknown unit")
        supplier = (
            None if supplier_id is None else one(Supplier.objects.all(), supplier_id, field="supplier_id")
        )
        key = {"material": material, "uom_id": uom_id, "basis": basis}
        last = MaterialPriceRevision.objects.filter(**key).aggregate(m=Max("revision_no"))["m"] or 0
        rev = MaterialPriceRevision.objects.create(
            **key,
            supplier=supplier,
            revision_no=last + 1,
            amount_rial=amount,
            effective_from=start,
            valid_until=last_day,
            reason=why,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        _write_period(uow, "propose", "proposed", rev)
    return rev


# ---------------------------------------------------------------------------------------------- decisions
def _write_period(
    uow: UnitOfWork,
    verb: str,
    event: str,
    rev: RateRevision | MaterialPriceRevision,
    before: str | None = None,
) -> None:
    if isinstance(rev, RateRevision):
        write(uow, RATE, verb, event, rev, before=before, card_id=rev.card_id, revision_no=rev.revision_no)
    else:
        write(
            uow,
            PRICE,
            verb,
            event,
            rev,
            before=before,
            material_id=rev.material_id,
            revision_no=rev.revision_no,
        )


def _decide[M: (RateRevision, MaterialPriceRevision)](
    caller: Caller,
    model: type[M],
    revision_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    key: tuple[str, ...],
    overlap: R10,
    request_id: uuid.UUID | None,
) -> M:
    if decision not in ("APPROVE", "REJECT"):
        refuse(R10.INVALID, field="decision")
    why = text(note, field="note")
    target = PeriodStatus.APPROVED if decision == "APPROVE" else PeriodStatus.REJECTED
    rows = model._default_manager
    with unit_of_work(caller.context(request_id)) as uow:
        rev = lock(model, revision_id)
        check_version(rev, expected_version)
        not_maker(caller, rev.proposed_by_id, rev.created_by_id)
        edge(machines.PERIOD, rev.status, target)
        if target == PeriodStatus.APPROVED:
            if rev.amount_rial > MAX_AMOUNT:  # proposed before the limit
                refuse(R10.INVALID, field="amount_rial", detail="above the technical limit")
            decided = rows.select_for_update().filter(
                status__in=[s for s in PERIOD_DECIDED if s != PeriodStatus.REJECTED],
                **{k: getattr(rev, k) for k in key},
            )
            touching = Q(effective_to__isnull=True) | Q(effective_to__gt=rev.effective_from)
            for old in decided.filter(touching):  # the open one, or an ended one that a past start would cut
                if old.effective_from >= rev.effective_from or old.status != PeriodStatus.APPROVED:
                    refuse(overlap, field="effective_from", detail="a decided revision starts on or after it")
                with db_guard(field="effective_from"):
                    rows.filter(pk=old.pk).update(
                        status=PeriodStatus.SUPERSEDED,
                        effective_to=rev.effective_from,
                        updated_by_id=caller.user_id,
                    )
                old.refresh_from_db()
                _write_period(uow, "supersede", "superseded", old, before=PeriodStatus.APPROVED)
        with db_guard(field="effective_from"):
            rows.filter(pk=rev.pk).update(
                status=target,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                decision_note=why,
                updated_by_id=caller.user_id,
            )
        rev.refresh_from_db()
        verb, event = ("approve", "approved") if target == PeriodStatus.APPROVED else ("reject", "rejected")
        _write_period(uow, verb, event, rev, before=PeriodStatus.PROPOSED)
    return rev


def decide_rate(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> RateRevision:
    authorize(caller, RATE_APPROVE)
    return _decide(
        caller, RateRevision, revision_id, decision=decision, note=note, expected_version=expected_version,
        key=("card_id",), overlap=R10.RATE_PERIOD_OVERLAP, request_id=request_id,
    )  # fmt: skip


def decide_material_price(
    caller: Caller,
    price_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> MaterialPriceRevision:
    authorize(caller, PRICE_APPROVE)
    return _decide(
        caller, MaterialPriceRevision, price_id, decision=decision, note=note,
        expected_version=expected_version, key=("material_id", "uom_id", "basis"),
        overlap=R10.PRICE_PERIOD_OVERLAP, request_id=request_id,
    )  # fmt: skip
