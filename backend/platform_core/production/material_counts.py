"""A wrong count of a delivery is corrected (REV-2142, DEC-122). Without this a count typed wrongly stops the
order for good: too little was "received", and only issuing material that does not exist would help.

**Asked and not approved** (register "DEC-122, wrong count of a delivery", card of 2027-01-02 13:22 UTC).
Option (a), built behind ``materials.MaterialRules.wrong_count_corrected``, is DEC-117 (a) applied to a count:
the supervisor of the line until the end of the shift that holds it, afterwards the production manager, always
with a reason. Each correction is a row of its own, so the first count stays visible. A count never falls
below what was used, asked back or gone back: the database says so with the balance itself
(``ck_production_material_receipt_lowered``)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.workflow.tasks import system_task

from . import materials
from .models import (
    BatchOperation,
    MaterialCountCorrection,
    MaterialReceiptBatch,
    ProductionMaterialReceipt,
    WorkOrder,
)
from .p7common import (
    authorize,
    changing,
    check_version,
    edge7,
    line_scope,
    not_same,
    policy_in_force,
    reason7,
)
from .policy import CorrectedBy
from .refusals import R7, refuse
from .shiftread import own_turn, turns_of
from .store import Store

CORRECT: Final = materials.CORRECT
_RULE_TEXT: Final = "who corrects a wrong count of a delivery was asked and is not approved yet"


def _turns(rows: Collection[ProductionMaterialReceipt]) -> dict[uuid.UUID, dict[uuid.UUID, CorrectedBy]]:
    """Counted delivery -> line of a batch named for it -> whose turn a correction is there, by the shift of
    that line that holds the count."""
    at = {r.pk: r.accepted_at for r in rows if r.accepted_at is not None}
    named: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for receipt, batch in MaterialReceiptBatch.objects.filter(material_receipt__in=at).values_list(
        "material_receipt_id", "work_batch_id"
    ):
        named[batch].append(receipt)
    stands = BatchOperation.objects.filter(work_batch__in=named, line__isnull=False)
    pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for batch, line in stands.values_list("work_batch_id", "line_id").distinct():
        if line is not None:
            pairs |= {(receipt, line) for receipt in named[batch]}
    ordered = sorted(pairs)
    out: dict[uuid.UUID, dict[uuid.UUID, CorrectedBy]] = defaultdict(dict)
    if ordered:
        turns = turns_of([(line, at[receipt]) for receipt, line in ordered], db_now())
        for (receipt, line), turn in zip(ordered, turns, strict=True):
            out[receipt][line] = turn
    return out


def corrected_by(rows: Collection[ProductionMaterialReceipt]) -> dict[uuid.UUID, CorrectedBy | None]:
    """For lists: whose turn a correction is; ``None``: nobody's (not counted, or the rule is switched
    off)."""
    if not materials.RULES.wrong_count_corrected:
        return dict.fromkeys((r.pk for r in rows), None)
    turns = _turns(rows)

    def of(r: ProductionMaterialReceipt) -> CorrectedBy | None:
        if r.state == "PENDING":
            return None
        return (
            CorrectedBy.LINE if CorrectedBy.LINE in turns[r.pk].values() else CorrectedBy.PRODUCTION_MANAGER
        )

    return {r.pk: of(r) for r in rows}


def _whose_turn(caller: Caller, row: ProductionMaterialReceipt, order: WorkOrder) -> None:
    """A delivery named for several lines: while the shift of one of them is open its supervisor corrects, and
    the production manager waits."""
    open_lines = [x for x, turn in _turns([row])[row.pk].items() if turn == CorrectedBy.LINE]
    if not open_lines:
        scope = materials._named_scope(row, order)
        own_turn(caller, CORRECT, scope, CorrectedBy.PRODUCTION_MANAGER)
        return
    for line in open_lines:
        try:
            own_turn(caller, CORRECT, line_scope(line), CorrectedBy.LINE)
            return
        except NotFound:  # another line of the same delivery
            continue
    refuse(R7.REVERSAL_WINDOW_CLOSED)


def correct_material_count(
    caller: Caller,
    material_receipt_id: Any,
    *,
    accepted_qty: Any,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ProductionMaterialReceipt:
    """The quantity that was really there when it was counted. Who issued the delivery does not correct its
    count, and is told about it when the count differs from the issue, before or now. The batches stay
    named."""
    row, order = materials._find(caller, CORRECT, material_receipt_id)
    if not materials.RULES.wrong_count_corrected:
        refuse(R7.MATERIAL_RULE_NOT_APPROVED, detail=_RULE_TEXT)
    n, why = materials._qty(accepted_qty, field="accepted_qty", zero=True), reason7(reason)

    def may() -> None:
        authorize(caller, CORRECT, materials._named_scope(row, order))

    with changing(caller, order.pk, may, request_id) as uow:
        policy_in_force().require(materials.RULE)
        materials._still_open(order)
        row.refresh_from_db()
        check_version(row, expected_version)
        materials._counted(row)
        entry, before = row.stock_ledger_entry, row.state
        assert row.accepted_qty is not None
        not_same(caller, entry.recorded_by_id, R7.RECEIVER_IS_SENDER)
        _whose_turn(caller, row, order)
        if n == row.accepted_qty:
            refuse(R7.INVALID, field="accepted_qty", detail="this is the count already")
        state = "ACCEPTED" if n == entry.qty else "DISPUTED"
        if state != before:
            edge7("production_material_receipt", before, state, field="state")
        was = row.accepted_qty
        MaterialCountCorrection.objects.create(
            material_receipt=row,
            correction_no=1 + MaterialCountCorrection.objects.filter(material_receipt=row).count(),
            qty_before=was,
            note_before=row.difference_note,
            qty_after=n,
            reason=why,
            corrected_by_id=caller.user_id,
        )
        ProductionMaterialReceipt.objects.filter(pk=row.pk).update(
            state=state,
            accepted_qty=n,
            difference_note="",
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        materials._event(
            uow, row, "correct_count", "count_corrected", before, reason=why, qty_before=str(was)
        )
        if "DISPUTED" in (before, state):
            system_task(
                uow,
                subject="شمارش تحویل مواد در تولید اصلاح شد؛ آن را دوباره بررسی کنید",
                assignee_user_id=entry.recorded_by_id,
                related_type="production_material_receipt",
                related_id=str(row.pk),
            )
        Store(order.pk).save_states()
    return row
