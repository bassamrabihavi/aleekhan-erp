"""Pay change requests, pay records and the logged reads of pay (PHASE_10 / 10.3; discovery 6.4, DEC-022,
INV-10-07, -08). Pay is the full cost to the employer per Jalali year (P10-D9).

* **Values** exist only encrypted (``vault``) and in the answers of :func:`get_member_pay` and
  :func:`get_pay_request`. Those two need ``hr.payroll.read`` with a fresh MFA (a request also opens for the
  decider of the stage it is waiting at, and for nobody else without that permission) and write
  ``hr_pay_access_log`` in the transaction of the read: without the row there is no answer. This transaction
  is the outermost one, so nothing can undo the row after the answer. A refused attempt is audited.
  ``reason``, ``note`` and ``purpose`` may quote a value: they stay in their own column.
* **Stages.** Each stage is decided by one person who is neither the requester nor the writer, nor an earlier
  decider, nor the member. WHO decides a stage (DEC-022) is a permission:
  ``hr.payroll_request.decide`` of the contract plus the one of the stage (:data:`STAGE_PERMISSION`). With the
  contract permission alone an HR person could give the management approval. Performance: production manager,
  HR: HR manager, management: owner (matrix v10.1, 1005). A request about somebody who holds the right of the
  stage himself is decided by another holder or by his **deputy** (P10-D18, P10-D20; 1010, 1013): a role whose
  right (:data:`DEPUTY_PERMISSION`) counts for such requests only. Without either it waits, and
  ``waiting_for`` says so.
* **Effect.** The pay record is written in the transaction of the last approval when the start date has come,
  otherwise by the job of :func:`pay_sweep` on that day; ``created_by`` is the person who gave the last
  approval.
  Requests that could never take effect are refused (start not after the newest record, or equal to that of
  another approved request), and approved requests of a member take effect in the order of their start.
* **Inactive persons** (P10-D12, the employer 2026-12-30): no request, no submission and no approval while the
  roster entry is not ACTIVE, also at a later stage. Rejecting and withdrawing stay possible. A change
  approved before keeps its approval and takes effect on its day. Database: 1009.
* **Cancelling** an approved change before its start date (P10-D11): ``pay_cancel``. While its cancellation
  waits, the change waits at the management stage again: same right, same deputy, same reads.
* No outbox event and no service account: only the sweep runs as the system, and it decides nothing.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from enum import StrEnum
from typing import Any, Final, NamedTuple, NoReturn

from django.db import IntegrityError, connection, transaction
from django.db.models import F, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.expressions import RawSQL
from django.views.decorators.debug import sensitive_variables

from platform_core.authz.policy import Caller, can
from platform_core.costing.p10common import (
    authorize,
    check_version,
    day,
    decimal_in,
    document_no,
    edge,
    lock,
    not_maker,
    one,
    outermost,
    text,
    today,
)
from platform_core.costing.p10engine import Record, Refused, refusals_recorded
from platform_core.costing.read import Slice, _page
from platform_core.costing.refusals import R10
from platform_core.costing.refusals import refuse as refuse10
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    EngineContractError,
    IdempotencyKeyReused,
    MfaRequired,
    NotFound,
    SelfApprovalForbidden,
)
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.identity.models import User, UserStatus
from platform_core.jobs.sweeps import PAGE, Sweep, SweepIncomplete
from platform_core.models import AuditOutcome
from platform_core.product_identity.usecase import GLOBAL_RECORD
from platform_core.workforce.models import MemberStatus, WorkforceMember

from . import machines, vault, views
from .models import (
    DECISION_STAGES,
    CancellationStatus,
    PayAccessLog,
    PayChangeCancellation,
    PayChangeDecision,
    PayChangeRequest,
    PayDecision,
    PayRecord,
    PayStage,
)
from .refusals import H10, refuse
from .skills import not_own

PAY_READ: Final = "hr.payroll.read"
READ: Final = "hr.payroll_request.read"
CREATE: Final = "hr.payroll_request.create"
DECIDE: Final = "hr.payroll_request.decide"
STAGE_PERMISSION: Final = {
    PayStage.PERFORMANCE_REVIEW: "hr.payroll_performance.decide",
    PayStage.HR_REVIEW: "hr.payroll_hr.decide",
    PayStage.MANAGEMENT_APPROVAL: "hr.payroll_management.decide",
}
# the right of the stage, but only for a request about a person who holds the stage himself (P10-D18, P10-D20)
DEPUTY_PERMISSION: Final = {
    PayStage.PERFORMANCE_REVIEW: "hr.payroll_performance.deputise",
    PayStage.HR_REVIEW: "hr.payroll_hr.deputise",
    PayStage.MANAGEMENT_APPROVAL: "hr.payroll_management.deputise",
}
_NEXT: Final = {
    PayStage.PERFORMANCE_REVIEW: PayStage.HR_REVIEW,
    PayStage.HR_REVIEW: PayStage.MANAGEMENT_APPROVAL,
    PayStage.MANAGEMENT_APPROVAL: PayStage.APPROVED,
}
REQUEST: Final = "hr.pay_change_request"
RECORD: Final = "hr.pay_record"


# ---------------------------------------------------------------------------------------------- helpers
def _to_audit(exc: AleekhanError) -> bool:
    """Every refusal for who the caller is, and the two that tell a pay fact: the start date of the newest pay
    of a person can be found by trying dates (REV-1070), and a typed value by trying values with a known
    idempotency key (REV-1102)."""
    told = (AccessDenied, MfaRequired, NotFound, SelfApprovalForbidden, IdempotencyKeyReused)
    return isinstance(exc, told) or any(e.code == H10.PAY_START_NOT_AFTER_LATEST for e in exc.errors)


@contextmanager
def refusal_audited(
    caller: Caller,
    action: str,
    resource: str,
    target: uuid.UUID | None,
    request_id: uuid.UUID | None,
    *,
    member_id: str | Callable[[], str | None] | None = None,
) -> Iterator[Refused]:
    """INV-10-08, TC20: a refused attempt on pay leaves an audit row, in the transaction that stores the
    refusal for its key or else in one of its own. ``member_id`` = the person named in the
    request, or how to find it out once the attempt is refused."""
    outermost()

    def row_of(exc: AleekhanError) -> Record | None:
        if not _to_audit(exc):
            return None
        about = member_id() if callable(member_id) else member_id
        return lambda uow: uow.audit(
            action=action,
            resource_type=resource,
            resource_id=str(target or ""),
            outcome=AuditOutcome.DENIED,
            after={
                "code": exc.code.value,
                "reasons": [e.code for e in exc.errors],
                **({"member_id": about} if about else {}),
            },
        )

    with refusals_recorded(caller, request_id, row_of) as refused:
        yield refused


@contextmanager
def _db_guard(too_late: str | None = None) -> Iterator[None]:
    """The checks above come first, so a refusal of the database is an error of this module. Only the name of
    the rule is kept: PostgreSQL adds the whole row to a constraint error. ``too_late`` = the rule that
    midnight can break between the check and the write; it is an ordinary refusal."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        rule = re.search(r"\b(?:ck|uq|fk)_\w+", str(exc))
        if rule and rule[0] == too_late:
            refuse_too_late()
        raise EngineContractError(f"pay write refused by {rule[0] if rule else 'the database'}") from None


def refuse_too_late() -> NoReturn:
    refuse(H10.PAY_CANCEL_TOO_LATE, field="effective_from", detail="the start date of this change has come")


def _audit(
    uow: UnitOfWork,
    verb: str,
    req: PayChangeRequest,
    before: str | None = None,
    *,
    deputy: bool = False,
    **more: Any,
) -> None:
    uow.audit(
        action=f"{REQUEST}.{verb}",
        resource_type=REQUEST,
        resource_id=str(req.pk),
        resource_version=req.row_version,
        before={"stage": before} if before else None,
        after={
            "stage": req.stage,
            "member_id": str(req.member_id),
            **({"as_deputy": True} if deputy else {}),
            **more,
        },
    )


def _active(member: WorkforceMember) -> None:
    """Read under the lock of the unit of work, which a deactivation takes as well."""
    if member.status != MemberStatus.ACTIVE:
        refuse(H10.PAY_MEMBER_INACTIVE, field="member_id", detail="this person is not active")


def _can_take_effect(member_id: uuid.UUID, start: dt.date) -> None:
    taken = PayRecord.objects.filter(member_id=member_id, effective_from__gte=start).exists()
    if (
        taken
        or PayChangeRequest.objects.filter(
            member_id=member_id, stage=PayStage.APPROVED, effective_from=start
        ).exists()
    ):
        refuse(
            H10.PAY_START_NOT_AFTER_LATEST,
            field="effective_from",
            detail="the start date is not after the newest approved pay of this person",
        )


# ---------------------------------------------------------------------------------------------- requests
@sensitive_variables("proposed_salary_value", "value")
def create_pay_request(
    caller: Caller,
    *,
    member_id: Any,
    proposed_salary_value: Any,
    effective_from: Any,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    authorize(caller, CREATE)
    value = decimal_in(proposed_salary_value, field="proposed_salary_value", places=4)
    start = day(effective_from, field="effective_from")
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        member = one(WorkforceMember.objects.all(), member_id, field="member_id")
        not_own(caller, member)
        _active(member)
        _can_take_effect(member.pk, start)
        pk = uuid.uuid4()
        key_ref, blob = vault.seal(value, pk)
        with _db_guard():
            req = PayChangeRequest.objects.create(
                id=pk,
                request_no=document_no("PR"),
                member=member,
                proposed_salary_value_encrypted=blob,
                proposed_salary_value_key_ref=key_ref,
                effective_from=start,
                reason=why,
                requested_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        req.refresh_from_db()
        _audit(uow, "create", req)
    return req


def _leave_draft(
    caller: Caller,
    pay_request_id: uuid.UUID,
    target: PayStage,
    verb: str,
    *,
    expected_version: int | None,
    request_id: uuid.UUID | None,
) -> PayChangeRequest:
    authorize(caller, CREATE)
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        req = lock(PayChangeRequest, pay_request_id)
        if req.requested_by_id != caller.user_id:  # an own draft only; another one does not exist here
            raise NotFound()
        check_version(req, expected_version)
        edge(machines.PAY, req.stage, target)
        if target == PayStage.PERFORMANCE_REVIEW:
            member = WorkforceMember.objects.get(pk=req.member_id)
            not_own(caller, member)  # linked after the draft
            _active(member)
            _can_take_effect(req.member_id, req.effective_from)
        PayChangeRequest.objects.filter(pk=req.pk).update(stage=target, updated_by_id=caller.user_id)
        req.refresh_from_db()
        _audit(uow, verb, req, before=PayStage.DRAFT)
    return req


def submit_pay_request(
    caller: Caller,
    pay_request_id: uuid.UUID,
    *,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    """Takes no reason: no column holds one, and a text is never accepted and lost."""
    return _leave_draft(
        caller, pay_request_id, PayStage.PERFORMANCE_REVIEW, "submit",
        expected_version=expected_version, request_id=request_id,
    )  # fmt: skip


def withdraw_pay_request(
    caller: Caller,
    pay_request_id: uuid.UUID,
    *,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    """No reason, as in :func:`submit_pay_request`."""
    return _leave_draft(
        caller, pay_request_id, PayStage.WITHDRAWN, "withdraw",
        expected_version=expected_version, request_id=request_id,
    )  # fmt: skip


def _stages(caller: Caller) -> list[PayStage]:
    return [stage for stage, permission in STAGE_PERMISSION.items() if _may(caller, permission)]


def _waiting(caller: Caller) -> Q:
    """What waits at a stage of the caller. One about himself does not exist for him (REV-1243)."""
    mine = Q(pk__in=[])
    for stage in _stages(caller):
        mine |= _at(stage)
    for stage in _deputy_stages(caller):
        mine |= _at(stage) & Q(member__user_id__in=_holders(STAGE_PERMISSION[stage]))
    return mine & ~Q(member__user_id=caller.user_id)


def _decidable(caller: Caller, *, cancellation: bool) -> Q:
    """What the caller himself can decide now: what waits at a stage of his, less what he made and, for a
    change, less what he decided at an earlier stage. Both decisions ask it (:func:`require_decidable`) and so
    does the list of waiting decisions (:func:`waiting_decisions`), so these cannot drift apart."""
    me = caller.user_id
    mine = _waiting(caller) & ~Q(requested_by_id=me) & ~Q(created_by_id=me)
    if cancellation:  # who decided the change may decide its cancellation
        asked = PayChangeCancellation.objects.filter(status=CancellationStatus.REQUESTED)
        asked = asked.filter(Q(requested_by_id=me) | Q(created_by_id=me))
        return mine & Q(stage=PayStage.APPROVED) & ~Q(pk__in=asked.values("request"))
    decided = PayChangeDecision.objects.filter(decided_by_id=me).values("request")
    return mine & Q(stage__in=DECISION_STAGES) & ~Q(pk__in=decided)


def require_decidable(caller: Caller, req: PayChangeRequest, *, cancellation: bool = False) -> None:
    """After the checks that name their reason: nobody decides what his list of decisions would not show."""
    if not PayChangeRequest.objects.filter(_decidable(caller, cancellation=cancellation), pk=req.pk).exists():
        raise AccessDenied()


def _at(stage: PayStage) -> Q:
    """What waits at a stage. An approved change whose cancellation is open waits at the last one."""
    if stage != PayStage.MANAGEMENT_APPROVAL:
        return Q(stage=stage)
    asked = PayChangeCancellation.objects.filter(status=CancellationStatus.REQUESTED).values("request")
    return Q(stage=stage) | Q(stage=PayStage.APPROVED, effective_from__gt=today(), pk__in=asked)


def _deputy_stages(caller: Caller) -> list[PayStage]:
    return [stage for stage, permission in DEPUTY_PERMISSION.items() if _may(caller, permission)]


def _holders(action: str) -> RawSQL:
    """The users with this right: the function that the guards of 1010, 1012 and 1013 ask."""
    return RawSQL("SELECT public.phase10_holders_of(%s)", [action])


def _right(caller: Caller, req: PayChangeRequest) -> str:
    """The permission with which the caller decides ``req`` at its stage, or its cancellation: the one of the
    stage, or that of the deputy of the person concerned. The refusal does not name it: it tells the stage."""
    stage = PayStage(req.stage) if req.stage in DECISION_STAGES else PayStage.MANAGEMENT_APPROVAL
    if _may(caller, STAGE_PERMISSION[stage]):
        return STAGE_PERMISSION[stage]
    if stage in _deputy_stages(caller):
        about = PayChangeRequest.objects.filter(
            pk=req.pk, member__user_id__in=_holders(STAGE_PERMISSION[stage])
        )
        if about.exists():
            return DEPUTY_PERMISSION[stage]
    raise AccessDenied()


class WaitingFor(StrEnum):
    """Who can decide a request at its stage now."""

    STAGE_HOLDER = "STAGE_HOLDER"
    DEPUTY = "DEPUTY"
    STAGE_HOLDER_MISSING = "STAGE_HOLDER_MISSING"  # nobody who may; he is no holder himself, so no deputy
    DEPUTY_MISSING = "DEPUTY_MISSING"  # about the holder himself, and no deputy is named who may decide


def open_cancellations(rows: Sequence[PayChangeRequest]) -> dict[uuid.UUID, PayChangeCancellation]:
    """Of the rows whose cancellation can still be decided."""
    on = today()
    ids = [r.pk for r in rows if r.stage == PayStage.APPROVED and r.effective_from > on]
    found = PayChangeCancellation.objects.filter(request__in=ids, status=CancellationStatus.REQUESTED)
    return {c.request_id: c for c in found}


def _waiting_for(
    rows: Sequence[PayChangeRequest], cancel: Mapping[uuid.UUID, PayChangeCancellation]
) -> dict[uuid.UUID, WaitingFor]:
    """Of the rows (with ``member``) at a decision stage or with an open cancellation, with the same number of
    queries for any page."""
    open_ = [r for r in rows if r.stage in DECISION_STAGES or r.pk in cancel]
    at = {r.pk: PayStage.MANAGEMENT_APPROVAL if r.pk in cancel else PayStage(r.stage) for r in open_}
    stages = set(at.values())
    actions = {p[s] for p in (STAGE_PERMISSION, DEPUTY_PERMISSION) for s in stages}
    held: dict[str, set[uuid.UUID]] = {}
    with connection.cursor() as cur:
        for action in actions:
            cur.execute("SELECT public.phase10_holders_of(%s)", [action])
            held[action] = {pk for (pk,) in cur.fetchall()}
    working = set(
        User.objects.filter(pk__in=set().union(*held.values()), status=UserStatus.ACTIVE).values_list(
            "pk", flat=True
        )
    )
    decided: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for pk, by in PayChangeDecision.objects.filter(request__in=open_).values_list("request", "decided_by"):
        decided[pk].add(by)
    out = {}
    for r in open_:
        stage, subject = at[r.pk], r.member.user_id
        able = working - {subject, r.requested_by_id, r.created_by_id}
        if (c := cancel.get(r.pk)) is not None:  # who decided the change may decide its cancellation
            able -= {c.requested_by_id, c.created_by_id}
        else:
            able -= decided[r.pk]
        holders = held[STAGE_PERMISSION[stage]]
        deputies = held[DEPUTY_PERMISSION[stage]]
        own = subject in holders
        if own and able & deputies:
            out[r.pk] = WaitingFor.DEPUTY
        elif able & holders:
            out[r.pk] = WaitingFor.STAGE_HOLDER
        elif own:
            out[r.pk] = WaitingFor.DEPUTY_MISSING
        else:
            out[r.pk] = WaitingFor.STAGE_HOLDER_MISSING
    return out


def _listed(caller: Caller) -> Q:
    """The rows of :func:`list_pay_requests`."""
    if _may(caller, PAY_READ):
        return Q()
    return Q(requested_by_id=caller.user_id) | _waiting(caller)


def _knows(caller: Caller, pay_request_id: uuid.UUID) -> bool:
    """Is it waiting at a stage of the caller, or in the list the caller may read?"""
    shown = _listed(caller) if _may(caller, READ) else _waiting(caller)
    return PayChangeRequest.objects.filter(shown, pk=pay_request_id).exists()


def check_decider(caller: Caller, pay_request_id: uuid.UUID, *, cancellation: bool = False) -> None:
    """Before a decision or its replay: a request the caller does not know is an unknown one (REV-1123). The
    own decision is known as long as the caller holds the permission of its stage; without it the stored
    answer is not given again (REV-1122). ``cancellation`` = the decision on the cancellation."""
    authorize(caller, DECIDE)
    own: PayStage | str | None
    if cancellation:
        decided = PayChangeCancellation.objects.filter(
            request_id=pay_request_id, decided_by_id=caller.user_id
        ).exists()
        own = PayStage.MANAGEMENT_APPROVAL if decided else None
    else:
        own = (
            PayChangeDecision.objects.filter(request_id=pay_request_id, decided_by_id=caller.user_id)
            .values_list("stage", flat=True)
            .first()
        )
    held = own is not None and own in {*_stages(caller), *_deputy_stages(caller)}
    if not held and not _knows(caller, pay_request_id):
        raise NotFound()
    if own is not None and not held:
        raise AccessDenied()


def decide_pay_request(
    caller: Caller,
    pay_request_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> PayChangeRequest:
    """Decide the current stage. The database moves the request when the decision row is inserted. Whoever
    does not know the request gets the answer of an unknown id, before its version and stage are looked at."""
    authorize(caller, DECIDE)
    if decision not in PayDecision.values:
        refuse10(R10.INVALID, field="decision")
    why = text(note, field="note")
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        req = lock(PayChangeRequest, pay_request_id)
        if not _knows(caller, req.pk):
            raise NotFound()
        check_version(req, expected_version)
        if req.stage not in DECISION_STAGES:
            refuse(H10.PAY_REQUEST_STAGE_ORDER, field="stage", detail="the request is at no decision stage")
        stage = PayStage(req.stage)
        right = _right(caller, req)
        authorize(caller, right)  # its fresh MFA
        member = WorkforceMember.objects.get(pk=req.member_id)
        not_own(caller, member)
        not_maker(caller, req.requested_by_id, req.created_by_id)
        if PayChangeDecision.objects.filter(request=req, decided_by_id=caller.user_id).exists():
            refuse(H10.PAY_STAGE_ALREADY_DECIDED, detail="nobody decides two stages of one request")
        require_decidable(caller, req)
        approve = decision == PayDecision.APPROVE
        edge(machines.PAY, stage, _NEXT[stage] if approve else PayStage.REJECTED)
        if approve:
            _active(member)
            _can_take_effect(req.member_id, req.effective_from)
        with _db_guard():
            PayChangeDecision.objects.create(
                request=req, stage=stage, decision=decision, decided_by_id=caller.user_id, note=why
            )
        req.refresh_from_db()
        _audit(
            uow,
            "approve" if approve else "reject",
            req,
            before=stage,
            deputy=right != STAGE_PERMISSION[stage],
        )
        if req.stage == PayStage.APPROVED:
            _apply_due(uow, req.member_id, today())
            req.refresh_from_db()
    return req


# ---------------------------------------------------------------------------------------------- effect
def _due(on: dt.date) -> Q:
    return Q(stage=PayStage.APPROVED, effective_from__lte=on)


def _apply_due(uow: UnitOfWork, member_id: uuid.UUID, on: dt.date) -> int:
    """Write the pay records of the member's due requests in the order of their start dates."""
    done = 0
    rows = PayChangeRequest.objects.select_for_update().filter(_due(on), member_id=member_id)
    for req in rows.order_by("effective_from"):
        undecided = PayChangeCancellation.objects.filter(
            request=req, status=CancellationStatus.REQUESTED
        ).exists()  # the database ends it with the change
        last = PayChangeDecision.objects.get(request=req, stage=PayStage.MANAGEMENT_APPROVAL)
        with _db_guard():
            rec = PayRecord.objects.create(
                member_id=member_id,
                salary_value_encrypted=bytes(req.proposed_salary_value_encrypted),
                salary_value_key_ref=req.proposed_salary_value_key_ref,
                effective_from=req.effective_from,
                source_request=req,
                created_by_id=last.decided_by_id,
            )
        req.refresh_from_db()
        uow.audit(
            action=f"{RECORD}.create",
            resource_type=RECORD,
            resource_id=str(rec.pk),
            after={"member_id": str(member_id), "source_request_id": str(req.pk)},
        )
        more: dict[str, Any] = {"cancellation": CancellationStatus.LAPSED.value} if undecided else {}
        _audit(uow, "take_effect", req, before=PayStage.APPROVED, **more)
        done += 1
    return done


class PaySweepIncomplete(SweepIncomplete):
    """Some persons could not be processed; everybody else was."""

    job_error_code = "PAY_SWEEP_INCOMPLETE"


def due_pay_members(after: uuid.UUID | None = None) -> QuerySet[PayChangeRequest, uuid.UUID]:
    """The persons with an approved change whose start date has come, in the order of the sweep."""
    due = PayChangeRequest.objects.filter(_due(today()))
    if after is not None:
        due = due.filter(member_id__gt=after)
    return due.order_by("member_id").values_list("member_id", flat=True).distinct()


def last_pay_written(members: Iterable[uuid.UUID], using: str = "default") -> dict[uuid.UUID, dt.datetime]:
    """When the newest pay record of each person was written: a failure before it is over."""
    rows = PayRecord.objects.using(using).filter(member_id__in=members).values("member_id")
    return {r["member_id"]: r["at"] for r in rows.annotate(at=Max("created_at"))}


def due_before_run(members: Iterable[uuid.UUID], on: dt.date) -> set[uuid.UUID]:
    """Those with an approved change that starts up to ``on`` and has no pay record yet (REV-1282)."""
    due = PayChangeRequest.objects.filter(_due(on), member_id__in=members)
    return set(due.values_list("member_id", flat=True))


def pay_sweep(*, page: int = PAGE, request_id: uuid.UUID | None = None) -> Sweep:
    """One run of the job ``pay_effect_sweep`` (system actor): the pay records of approved requests whose
    start date has come, also of days that were missed. One transaction per person, who is looked at again
    under the lock, so two runs at once and a run after a crash write each record once."""

    def apply(member_id: uuid.UUID) -> int:
        written = 0
        ctx = RequestContext(Actor.system(), request_id=request_id)
        with unit_of_work_or_nothing(ctx, require_event=False) as uow:
            written = _apply_due(uow, member_id, today())
            if not written:  # another run was first
                raise NothingToDo
        return written

    return Sweep(RECORD, due_pay_members, apply, page=page, incomplete=PaySweepIncomplete)


def apply_due_pay(*, limit: int = PAGE, request_id: uuid.UUID | None = None) -> int:
    """A whole :func:`pay_sweep`, ``limit`` persons at a time. The failures are reported at the end by
    :class:`PaySweepIncomplete`."""
    return pay_sweep(page=limit, request_id=request_id).run()


# ---------------------------------------------------------------------------------------------- reads
def list_pay_requests(
    caller: Caller,
    *,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> Slice[dict[str, Any]]:
    """Without values, with the name of the person. Requests he made and those waiting at a stage he may
    decide, except about himself; all of them for a reader of pay. A deputy finds only those about the
    person he stands in for. ``waiting_for`` = who can decide it now (:class:`WaitingFor`)."""
    with refusal_audited(caller, f"{REQUEST}.list", REQUEST, None, request_id):
        authorize(caller, READ)
    rows = PayChangeRequest.objects.filter(_listed(caller)).select_related("member")
    page = _page(rows, after, limit)
    cancel = open_cancellations(page)
    waits = _waiting_for(page, cancel)
    return page.map(lambda r: views.pay_request_item(r, waits.get(r.pk), r.pk in cancel))


class WaitingDecision(NamedTuple):
    """All that the list of waiting decisions may tell, because it opens without a fresh MFA: no person, no
    value, no reason and no stage (REV-1530)."""

    id: uuid.UUID
    request_no: str
    since: dt.datetime
    version: int


def waiting_decisions(caller: Caller, *, cancellation: bool, limit: int) -> list[WaitingDecision]:
    """What the caller can decide now, the newest first; for anybody without a part an empty list. No pay is
    read, so nothing is logged. ``since`` = the submission or the decision of the stage before; for a
    cancellation, when it was asked for."""
    if not _may(caller, DECIDE):
        return []
    asked = PayChangeCancellation.objects.filter(request=OuterRef("pk"), status=CancellationStatus.REQUESTED)
    since = Subquery(asked.values("created_at")[:1]) if cancellation else F("updated_at")
    rows = PayChangeRequest.objects.filter(_decidable(caller, cancellation=cancellation))
    rows = rows.annotate(since=since).order_by("-since", "pk")[:limit]
    return [WaitingDecision(*row) for row in rows.values_list("pk", "request_no", "since", "row_version")]


def _may(caller: Caller, action: str) -> bool:
    try:
        return can(caller, action, GLOBAL_RECORD)
    except AccessDenied:  # not in the catalogue
        return False


def _log(
    uow: UnitOfWork,
    caller: Caller,
    member_id: uuid.UUID,
    why: str,
    request_id: uuid.UUID | None,
    req: PayChangeRequest | None = None,
) -> uuid.UUID:
    row = PayAccessLog.objects.create(
        actor_id=caller.user_id,
        member_id=member_id,
        pay_change_request=req,
        purpose=why,
        request_id=request_id,
    )
    uow.audit(
        action="hr.pay.read",
        resource_type="hr.pay" if req is None else REQUEST,
        resource_id=str(member_id if req is None else req.pk),
        after={"access_log_id": str(row.pk)},
    )
    return row.pk


@sensitive_variables()
def get_member_pay(
    caller: Caller, member_id: uuid.UUID, *, purpose: Any, request_id: uuid.UUID | None = None
) -> dict[str, Any]:
    with refusal_audited(caller, "hr.pay.read", "hr.pay", member_id, request_id):
        authorize(caller, PAY_READ)
        why = text(purpose, field="purpose")
        with unit_of_work(caller.context(request_id), require_event=False) as uow:
            if not WorkforceMember.objects.filter(pk=member_id).exists():
                raise NotFound()
            log_id = _log(uow, caller, member_id, why, request_id)
            rows = list(PayRecord.objects.filter(member_id=member_id).order_by("effective_from"))
            ends = [*(r.effective_from for r in rows[1:]), None][: len(rows)]  # no record: nothing ends
            records = [
                views.member_pay_record(
                    r,
                    vault.unseal(
                        r.salary_value_encrypted,
                        key_ref=r.salary_value_key_ref,
                        request_id=r.source_request_id,
                    ),
                    end,
                )
                for r, end in zip(rows, ends, strict=True)
            ]
    return {"member_id": str(member_id), "records": records, "access_log_id": str(log_id)}


@sensitive_variables()
def get_pay_request(
    caller: Caller, pay_request_id: uuid.UUID, *, purpose: Any, request_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """It shows a pay value, so besides the permission of the contract it needs ``hr.payroll.read``, or the
    one of the stage the request is waiting at. Whoever has only the latter sees no other request and none
    about himself, and this one no longer after the stage is decided."""
    with refusal_audited(caller, "hr.pay.read", REQUEST, pay_request_id, request_id):
        authorize(caller, READ)
        stages = [] if _may(caller, PAY_READ) else [*_stages(caller), *_deputy_stages(caller)]
        if not stages:
            authorize(caller, PAY_READ)
        why = text(purpose, field="purpose")
        with unit_of_work(caller.context(request_id), require_event=False) as uow:
            req = PayChangeRequest.objects.filter(pk=pay_request_id).first()
            waits = PayChangeRequest.objects.filter(_waiting(caller), pk=pay_request_id)
            if req is None or (stages and not waits.exists()):
                raise NotFound()
            if stages:
                authorize(caller, _right(caller, req))  # its fresh MFA
                not_maker(caller, req.requested_by_id, req.created_by_id)
            log_id = _log(uow, caller, req.member_id, why, request_id, req)
            value = vault.unseal(
                req.proposed_salary_value_encrypted,
                key_ref=req.proposed_salary_value_key_ref,
                request_id=req.pk,
            )
            decisions = list(PayChangeDecision.objects.filter(request=req).order_by("decided_at"))
            asked = list(PayChangeCancellation.objects.filter(request=req).order_by("created_at"))
            cancel = open_cancellations([req])
            waiting = _waiting_for([req], cancel).get(req.pk)
            answer = views.pay_request(req, value, decisions, asked, log_id, waiting, req.pk in cancel)
    return answer
