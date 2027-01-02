"""Cancelling an approved pay change before its start date (PHASE_10 / 10.3m; P10-D11 (a), the employer
2026-12-30).

* HR asks with a reason (the right to create a request, for any request the person may read), the owner
  approves; for a change about the owner himself another owner or his deputy does (``pay._right``, P10-D18).
  Not decided by who asked for the cancellation or for the change, nor by the person concerned. Who approved
  the change may decide.
* Only an APPROVED change whose start date is later than today in Tehran, both when it is asked and when it is
  decided. Every write of pay takes the lock of the unit of work, the job that writes the pay record too, so
  one of the two sees the other. Database: 1012.
* Also for an inactive person: a cancellation writes no pay (P10-D12 stops new pay only).
* A refused cancellation leaves the change approved, and HR may ask again. One that nobody decided ends with
  the change (LAPSED).
* Reason and note stay in their row: not in the audit row, and there is no event. ``expected_version`` is the
  one of the pay change request, which moves with each step here.
"""

from __future__ import annotations

import uuid
from typing import Any

from platform_core.authz.policy import Caller
from platform_core.costing.p10common import authorize, check_version, edge, lock, not_maker, text, today
from platform_core.costing.refusals import R10
from platform_core.costing.refusals import refuse as refuse10
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.workforce.models import WorkforceMember

from . import machines, pay
from .models import CancellationStatus, PayChangeCancellation, PayChangeRequest, PayDecision, PayStage
from .refusals import H10, refuse
from .skills import not_own

_TOO_LATE = "ck_hr_pay_change_cancellation_before_start"


def _can_still_be_cancelled(req: PayChangeRequest) -> None:
    over = req.stage == PayStage.APPROVED and req.effective_from <= today()
    if over or req.stage == PayStage.EFFECTIVE:
        pay.refuse_too_late()
    edge(machines.PAY, req.stage, PayStage.CANCELLED)


def _next_version(caller: Caller, req: PayChangeRequest) -> None:
    PayChangeRequest.objects.filter(pk=req.pk).update(updated_by_id=caller.user_id)
    req.refresh_from_db()


def request_cancellation(
    caller: Caller,
    pay_request_id: uuid.UUID,
    *,
    reason: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    authorize(caller, pay.CREATE)
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        req = lock(PayChangeRequest, pay_request_id)
        if not PayChangeRequest.objects.filter(pay._listed(caller), pk=req.pk).exists():
            raise NotFound()
        check_version(req, expected_version)
        not_own(caller, WorkforceMember.objects.get(pk=req.member_id))
        _can_still_be_cancelled(req)
        if pay.open_cancellations([req]):
            refuse(
                H10.PAY_CANCEL_PENDING, detail="a cancellation of this change already waits for its decision"
            )
        with pay._db_guard(_TOO_LATE):
            row = PayChangeCancellation.objects.create(
                request=req,
                reason=why,
                requested_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        _next_version(caller, req)
        pay._audit(uow, "cancel_request", req, before=PayStage.APPROVED, cancellation_id=str(row.pk))
    return req


def decide_cancellation(
    caller: Caller,
    pay_request_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    """The order of checks of :func:`pay.decide_pay_request`. The database moves the change to CANCELLED."""
    authorize(caller, pay.DECIDE)
    if decision not in PayDecision.values:
        refuse10(R10.INVALID, field="decision")
    why = text(note, field="note")
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        req = lock(PayChangeRequest, pay_request_id)
        if not pay._knows(caller, req.pk):
            raise NotFound()
        check_version(req, expected_version)
        right = pay._right(caller, req)
        authorize(caller, right)  # its fresh MFA
        not_own(caller, WorkforceMember.objects.get(pk=req.member_id))
        _can_still_be_cancelled(req)
        row = pay.open_cancellations([req]).get(req.pk)
        if row is None:
            refuse10(R10.STATE_NOT_ALLOWED, field="status", detail="nobody asked to cancel this change")
        not_maker(caller, req.requested_by_id, req.created_by_id, row.requested_by_id, row.created_by_id)
        pay.require_decidable(caller, req, cancellation=True)
        approve = decision == PayDecision.APPROVE
        with pay._db_guard(_TOO_LATE):
            PayChangeCancellation.objects.filter(pk=row.pk).update(
                status=CancellationStatus.APPROVED if approve else CancellationStatus.REJECTED,
                decided_by_id=caller.user_id,
                decision_note=why,
                updated_by_id=caller.user_id,
            )
        if not approve:
            _next_version(caller, req)
        req.refresh_from_db()
        pay._audit(
            uow,
            "cancel_approve" if approve else "cancel_reject",
            req,
            before=PayStage.APPROVED,
            deputy=right != pay.STAGE_PERMISSION[PayStage.MANAGEMENT_APPROVAL],
            cancellation_id=str(row.pk),
        )
    return req
