"""Tool fabrication request - the six stages of page 10 (PHASE_03 / 03.3; C-90, SUP-01..05, ENG-05, DEC-064,
STATE_TRANSITIONS 6.8). One aggregate, each stage owned by one role:

    1 need       -> NEED_DRAFT            engineering.tool_fabrication.request; an APPROVED revision of a
    live tool
                                          (a cliche revision also customer-APPROVED and not DISPUTED,
                                          DEC-009);
                                          idempotent on ``idempotency_key``; one open request per (tool,
                                          need type)
    2 approve    NEED_DRAFT -> NEED_APPROVED   engineering.tool_fabrication.approve (fresh MFA, BA), !=
    requester
    3 supply     NEED_APPROVED -> IN_SUPPLY -> IN_FABRICATION   supply.tool_fabrication.manage (accept, start,
                                          follow-up notes, supplier promises with a contiguous seq)
    4 ready      IN_FABRICATION -> READY_ANNOUNCED   Supply records the supplier's notice - NOT a receipt
    (SUP-03)
    5 receipt    -> PARTIALLY_RECEIVED | RECEIVED   toolroom only (``toolroom.services.record_receipt``)
    6 fit        RECEIVED -> READY_FOR_USE   engineering.tool.confirm_fit on an AVAILABLE received copy
    cancel       any open stage before a receipt -> CANCELLED (reason)

Supply never posts a physical receipt; Engineering never moves a copy (DEC-064: the toolroom records every
physical fact).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.supply.models import FabricationFollowUp, FollowUpKind, SupplierPromise
from platform_core.toolroom.models import ToolCondition, ToolInstance

from . import machines
from .common import (
    authorize,
    check_version,
    edge,
    lock,
    next_number,
    not_maker,
    optional_text,
    reason_text,
    record,
    uuid_of,
    via_role,
)
from .mirror import advance_candidates
from .models import (
    FABRICATION_CLOSED,
    CandidateStatus,
    ClicheRevision,
    ClicheStatus,
    CustomerApproval,
    DieStatus,
    FabricationStatus,
    NeedType,
    RevisionStatus,
    ToolFabricationRequest,
)
from .refusals import Reason, refuse
from .tools import SPECS, spec

REQUEST: Final = "engineering.tool_fabrication.request"
APPROVE: Final = "engineering.tool_fabrication.approve"
SUPPLY: Final = "supply.tool_fabrication.manage"
FIT: Final = "engineering.tool.confirm_fit"
FAB: Final = "engineering.tool_fabrication"
MAX_QUANTITY: Final = 1000
_REV_FIELD: Final = {
    "die": "die_revision",
    "cliche": "cliche_revision",
    "jig": "jig_revision",
    "skiving": "skiving_revision",
}
_TOOL_FIELD: Final = {"die": "die", "cliche": "cliche", "jig": "jig", "skiving": "skiving_plan"}
KIND_OF_TOOL_KIND: Final = {s.tool_kind: k for k, s in SPECS.items()}


def _payload(r: ToolFabricationRequest) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "request_no": r.request_no,
        "tool_kind": r.tool_kind,
        "tool_id": str(r.tool_id),
        "status": r.status,
    }


def _write(
    uow: UnitOfWork, verb: str, event: str, r: ToolFabricationRequest, *, producer: str = FAB, **kw: Any
) -> None:
    record(
        uow,
        action=f"{producer}.{verb}",
        resource_type=FAB,
        obj=r,
        event=f"{FAB}.{event}",
        payload=_payload(r),
        after={
            "status": r.status,
            "received_quantity": r.received_quantity,
            "quarantined_quantity": r.quarantined_quantity,
        },
        **kw,
    )


def _move(
    uow: UnitOfWork,
    caller: Caller,
    r: ToolFabricationRequest,
    to: str,
    verb: str,
    event: str,
    *,
    producer: str = FAB,
    reason: str = "",
    scope: dict[str, Any] | None = None,
    **update: Any,
) -> ToolFabricationRequest:
    before = r.status
    edge(machines.FABRICATION, r.status, to)
    with db_rules():
        ToolFabricationRequest.objects.filter(pk=r.pk).update(
            status=to, updated_by_id=caller.user_id, **update
        )
    r.refresh_from_db()
    _write(uow, verb, event, r, producer=producer, before={"status": before}, reason=reason, scope=scope)
    return r


# ----------------------------------------------------------------------------------------- 1-2 Engineering
def create_fabrication_request(
    caller: Caller,
    *,
    tool_kind: str,
    revision_id: uuid.UUID,
    need_type: str,
    quantity: int,
    idempotency_key: uuid.UUID,
    needed_by: dt.date | None = None,
    similar_check_note: str = "",
    request_id: uuid.UUID | None = None,
) -> tuple[ToolFabricationRequest, bool]:
    """Returns ``(request, replayed)``."""
    authorize(caller, REQUEST)
    s = spec(tool_kind)
    key = uuid_of(idempotency_key, field="idempotency_key")
    if need_type not in NeedType.values:
        refuse(Reason.INVALID, field="need_type")
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1 or quantity > MAX_QUANTITY:
        refuse(Reason.QUANTITY_NOT_POSITIVE, field="quantity")
    if needed_by is not None and not isinstance(needed_by, dt.date):
        refuse(Reason.INVALID, field="needed_by")
    note = optional_text(similar_check_note, max_len=2000, field="similar_check_note")
    rev_field = _REV_FIELD[s.kind]

    def same(r: ToolFabricationRequest) -> bool:
        return bool(
            getattr(r, f"{rev_field}_id") == revision_id
            and r.need_type == need_type
            and r.quantity == quantity
        )

    existing = ToolFabricationRequest.objects.filter(create_idempotency_key=key).first()
    if existing is not None:
        if not same(existing):
            refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return existing, True
    out: list[tuple[ToolFabricationRequest, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        rev = lock(s.rev_model, revision_id)
        again = ToolFabricationRequest.objects.filter(create_idempotency_key=key).first()
        if again is not None:
            if not same(again):
                refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            out.append((again, True))
            raise NothingToDo()
        if rev.status != RevisionStatus.APPROVED:
            refuse(Reason.TOOL_REVISION_NOT_APPROVED, field="revision_id")
        tool = lock(s.tool_model, getattr(rev, f"{s.owner}_id"))
        if tool.status in ("RETIRED", DieStatus.DISPUTED):
            refuse(
                Reason.CLICHE_DISPUTED
                if s.kind == "cliche" and tool.status == ClicheStatus.DISPUTED
                else Reason.TOOL_NOT_ACTIVE,
                field="revision_id",
            )
        if isinstance(rev, ClicheRevision) and rev.customer_approval != CustomerApproval.APPROVED:
            refuse(Reason.CLICHE_CUSTOMER_NOT_APPROVED, field="revision_id")
        if (
            ToolFabricationRequest.objects.filter(tool_kind=s.tool_kind, tool_id=tool.pk, need_type=need_type)
            .exclude(status__in=FABRICATION_CLOSED)
            .exists()
        ):
            refuse(Reason.OPEN_FABRICATION_REQUEST_EXISTS, field="revision_id")
        with db_rules():
            r = ToolFabricationRequest.objects.create(
                request_no=next_number("fab_request"),
                tool_kind=s.tool_kind,
                tool_id=tool.pk,
                **{_TOOL_FIELD[s.kind]: tool, rev_field: rev},
                need_type=need_type,
                quantity=quantity,
                needed_by=needed_by,
                similar_check_note=note,
                create_idempotency_key=key,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        r.refresh_from_db()
        _write(uow, "create", "created", r, scope={"need_type": need_type, "quantity": quantity})
        out.append((r, False))
    return out[0]


def approve_fabrication_request(
    caller: Caller, request_pk: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ToolFabricationRequest:
    decision = authorize(caller, APPROVE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        not_maker(caller, r.created_by_id, Reason.APPROVER_IS_MAKER, field="fabrication_request")
        _move(
            uow,
            caller,
            r,
            FabricationStatus.NEED_APPROVED,
            "approve",
            "approved",
            scope=via_role(decision),
            approved_by_id=caller.user_id,
            approved_at=Now(),
        )
    return r


def cancel_fabrication_request(
    caller: Caller,
    request_pk: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> ToolFabricationRequest:
    """Engineering (requester or approver) cancels before any copy was received."""
    authorize(caller, REQUEST)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        _move(
            uow,
            caller,
            r,
            FabricationStatus.CANCELLED,
            "cancel",
            "cancelled",
            reason=text,
            cancel_reason=text,
        )
    return r


# ------------------------------------------------------------------------------------------------ 3-4 Supply
def _follow_up(r: ToolFabricationRequest, caller: Caller, kind: str, note: str) -> FabricationFollowUp:
    with db_rules():
        return FabricationFollowUp.objects.create(
            fabrication_request=r, kind=kind, note=note, recorded_by_id=caller.user_id
        )


def accept_fabrication_request(
    caller: Caller,
    request_pk: uuid.UUID,
    *,
    expected_version: int,
    supplier_ref: str = "",
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> ToolFabricationRequest:
    authorize(caller, SUPPLY)
    supplier = optional_text(supplier_ref, max_len=200, field="supplier_ref")
    text = optional_text(note, max_len=2000, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        edge(machines.FABRICATION, r.status, FabricationStatus.IN_SUPPLY)
        _follow_up(r, caller, FollowUpKind.ACCEPTED, text)
        _move(
            uow,
            caller,
            r,
            FabricationStatus.IN_SUPPLY,
            "accept",
            "accepted",
            producer="supply.tool_fabrication",
            accepted_by_id=caller.user_id,
            accepted_at=Now(),
            supplier_ref=supplier,
        )
    return r


def start_fabrication(
    caller: Caller, request_pk: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ToolFabricationRequest:
    authorize(caller, SUPPLY)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        _move(
            uow,
            caller,
            r,
            FabricationStatus.IN_FABRICATION,
            "start",
            "in_fabrication",
            producer="supply.tool_fabrication",
        )
    return r


def add_follow_up(
    caller: Caller, request_pk: uuid.UUID, *, note: str, request_id: uuid.UUID | None = None
) -> FabricationFollowUp:
    authorize(caller, SUPPLY)
    text = reason_text(note, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        if r.status in (FabricationStatus.NEED_DRAFT, *FABRICATION_CLOSED):
            refuse(Reason.STATE_NOT_ALLOWED, field="fabrication_request")
        f = _follow_up(r, caller, FollowUpKind.FOLLOW_UP, text)
        record(
            uow,
            action="supply.tool_fabrication.follow_up",
            resource_type="supply.follow_up",
            obj=f,
            event="supply.tool_fabrication.follow_up_added",
            payload={"id": str(f.pk), "fabrication_request_id": str(r.pk), "kind": f.kind},
        )
    return f


def add_supplier_promise(
    caller: Caller,
    request_pk: uuid.UUID,
    *,
    promised_date: dt.date,
    supplier_ref: str = "",
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> SupplierPromise:
    """A dated supplier promise; ``seq`` = last + 1 under the request row lock (contiguous, SUP-02)."""
    authorize(caller, SUPPLY)
    if not isinstance(promised_date, dt.date) or isinstance(promised_date, dt.datetime):
        refuse(Reason.INVALID, field="promised_date")
    supplier = optional_text(supplier_ref, max_len=200, field="supplier_ref")
    text = optional_text(note, max_len=2000, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        if r.status not in (
            FabricationStatus.IN_SUPPLY,
            FabricationStatus.IN_FABRICATION,
            FabricationStatus.READY_ANNOUNCED,
            FabricationStatus.PARTIALLY_RECEIVED,
        ):
            refuse(Reason.STATE_NOT_ALLOWED, field="fabrication_request")
        last = SupplierPromise.objects.filter(fabrication_request=r).aggregate(m=Max("seq"))["m"] or 0
        with db_rules():
            p = SupplierPromise.objects.create(
                fabrication_request=r,
                seq=last + 1,
                promised_date=promised_date,
                supplier_ref=supplier,
                note=text,
                recorded_by_id=caller.user_id,
            )
        record(
            uow,
            action="supply.tool_fabrication.promise",
            resource_type="supply.promise",
            obj=p,
            event="supply.tool_fabrication.promise_recorded",
            payload={"id": str(p.pk), "fabrication_request_id": str(r.pk), "seq": p.seq},
            after={"seq": p.seq, "promised_date": promised_date.isoformat()},
        )
    return p


def announce_ready(
    caller: Caller,
    request_pk: uuid.UUID,
    *,
    expected_version: int,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> ToolFabricationRequest:
    """The supplier says the tool is ready: a notice, never a receipt (SUP-03)."""
    authorize(caller, SUPPLY)
    text = optional_text(note, max_len=2000, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        edge(machines.FABRICATION, r.status, FabricationStatus.READY_ANNOUNCED)
        _follow_up(r, caller, FollowUpKind.READY_ANNOUNCED, text)
        _move(
            uow,
            caller,
            r,
            FabricationStatus.READY_ANNOUNCED,
            "announce_ready",
            "ready_announced",
            producer="supply.tool_fabrication",
        )
    return r


# ---------------------------------------------------------------------------------------------- 6 fit
def confirm_fit(
    caller: Caller,
    request_pk: uuid.UUID,
    *,
    instance_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ToolFabricationRequest:
    """Engineering confirms the fit of one AVAILABLE received copy: RECEIVED -> READY_FOR_USE."""
    decision = authorize(caller, FIT)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ToolFabricationRequest, request_pk)
        check_version(r, expected_version)
        edge(machines.FABRICATION, r.status, FabricationStatus.READY_FOR_USE)
        inst = lock(ToolInstance, instance_id)
        if inst.receipt.fabrication_request_id != r.pk:
            refuse(Reason.TOOL_OF_OTHER_REQUEST, field="instance_id")
        if inst.condition != ToolCondition.AVAILABLE:
            refuse(Reason.FIT_NOT_POSSIBLE, field="instance_id", detail="only an AVAILABLE copy is fitted")
        ToolInstance.objects.filter(pk=inst.pk).update(
            fit_confirmed=True,
            fit_confirmed_by_id=caller.user_id,
            fit_confirmed_at=Now(),
            updated_by_id=caller.user_id,
        )
        inst.refresh_from_db()
        record(
            uow,
            action="engineering.tool.confirm_fit",
            resource_type="toolroom.instance",
            obj=inst,
            event="engineering.tool.fit_confirmed",
            payload={"id": str(inst.pk), "tool_kind": inst.tool_kind, "tool_id": str(inst.tool_id)},
            after={"fit_confirmed": True},
            scope=via_role(decision),
        )
        _move(uow, caller, r, FabricationStatus.READY_FOR_USE, "confirm_fit", "ready_for_use")
        if r.die_id is not None:
            advance_candidates(uow, r.die_id, CandidateStatus.TOOL_READY, user_id=caller.user_id)
    return r


def find_request(request_pk: uuid.UUID) -> ToolFabricationRequest:
    r = ToolFabricationRequest.objects.filter(pk=request_pk).first()
    if r is None:
        raise NotFound()
    return r
