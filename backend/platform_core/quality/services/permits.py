"""Deviation permits (6.8): one serial, a quantity, a revision and a time window.

DECIDED (DEC-019 Q1): a grade permit is for a LOWER grade than required. DECIDED (DEC-019 Q6, employer card
2026-12-23 04:34 UTC): it needs the quality manager and the commercial manager, two different people, and the
written consent of the customer. The database refuses APPROVED without these too.
OPEN: the longest window of a permit (none is enforced), and who approves the other kinds (N8-8: closed gate;
the code behind it is the recommended option, ``gates.IMPLEMENTED``).

"Used up" is no state. What is left is ``pure.remaining_quantity``; the release records it needs come with
PHASE_07, so no permit can be used yet. An approved permit whose window is over is not valid whatever its
stored state says; :func:`expire_due` only writes the state down."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller, business_grants
from platform_core.commercial.models import CustomerOrderLine
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing
from platform_core.engineering.models import TechnicalPackage
from platform_core.material.models import MaterialItem
from platform_core.product_identity.models import Serial

from .. import gates, inputs, machines
from ..commands import PERMISSION, Command, Outcome, db_guard, run
from ..common import SubjectKind
from ..models import (
    DeviationCapacity,
    DeviationKind,
    DeviationState,
    QualityDeviationPermit,
    QualityDeviationPermitApproval,
    QualityGrade,
    QualitySpecRevision,
)
from ..pure import GradeAnswer, GradeFacts, compare_grades
from ..refusals import R8, refuse
from . import goods

RES: Final = "quality.deviation_permit"
UNITS: Final = ("PIECE", "PAIR")
# In which capacity a role approves. QA and COMMERCIAL: DEC-019 Q6; the others are a proposal (N8-8). The
# first two hold the approval permission (matrix migration, N8-1); the other two do not.
CAPACITY_ROLES: Final[Mapping[str, frozenset[str]]] = {
    DeviationCapacity.QA: frozenset({"quality_manager"}),
    DeviationCapacity.COMMERCIAL: frozenset({"commercial_manager"}),
    DeviationCapacity.ENGINEERING: frozenset({"engineering_approver"}),
    DeviationCapacity.PLANNING: frozenset({"planning_manager"}),
}


def needed_capacities(kind: str) -> frozenset[str]:
    """Lower grade: quality and commercial (DEC-019 Q6). Other kinds: a PROPOSAL behind the gate N8-8, with
    engineering for material and process."""
    base = {DeviationCapacity.QA.value, DeviationCapacity.COMMERCIAL.value}
    if kind in (DeviationKind.MATERIAL_SUBSTITUTION, DeviationKind.PROCESS_CHANGE):
        base.add(DeviationCapacity.ENGINEERING.value)
    return frozenset(base)


def _payload(p: QualityDeviationPermit) -> dict[str, Any]:
    return {"id": str(p.pk), "serial_id": str(p.serial_id), "state": p.state}


def _record(
    c: Command, p: QualityDeviationPermit, verb: str, event: str, reason: str = "", **after: Any
) -> Outcome:
    c.record(p, RES, verb, event, payload=_payload(p), reason=reason, after=after or None)
    return Outcome.of(p)


# ------------------------------------------------------------------------------------------- content
def _facts(g: QualityGrade) -> GradeFacts:
    return GradeFacts(g.pk, g.applies_to, g.status, g.rank)


def _check_grades(kind: str, required: uuid.UUID | None, accepted: uuid.UUID | None) -> None:
    if (required is None) != (accepted is None) or (required is not None) != (
        kind == DeviationKind.GRADE_DIFFERENCE
    ):
        refuse(
            R8.DEVIATION_GRADES_MISSING,
            field="required_grade_id",
            detail="a grade permit names both grades, another kind names none",
        )
    if required is None or accepted is None:
        return
    pair = [_facts(inputs.exists(QualityGrade, pk)) for pk in (required, accepted)]
    comparison = compare_grades(*pair)
    if comparison.reason is not None:
        refuse(comparison.reason, field="accepted_grade_id")
    if comparison.answer != GradeAnswer.PERMIT_NEEDED:
        refuse(
            R8.DEVIATION_GRADES_NOT_LOWER,
            field="accepted_grade_id",
            detail="the same or a higher grade needs no permit (DEC-019 Q1)",
        )


def _check_references(serial: Serial, values: Mapping[str, Any]) -> None:
    spec_revision, package = values["spec_revision_id"], values["technical_package_id"]
    if spec_revision is None and package is None:
        refuse(R8.DEVIATION_REVISION_MISSING, field="spec_revision_id", detail="a permit names a revision")
    if spec_revision is not None:
        rev = inputs.exists(QualitySpecRevision, spec_revision)
        line = CustomerOrderLine.objects.select_related("order").filter(serial=serial).first()
        spec = rev.spec
        if line is None or spec.customer_id != line.order.customer_id or spec.subject != SubjectKind.PRODUCT:
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="spec_revision_id", detail="not of this customer")
        if rev.status != "APPROVED" or (rev.effective_to is not None and rev.effective_to <= db_now()):
            refuse(R8.NO_APPROVED_SPEC, field="spec_revision_id", detail="the revision is not approved (now)")
        if spec.product_class_id not in (None, serial.style_revision.style.product.product_type_id):
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="spec_revision_id", detail="of another product type")
        if (rev.effective_from is not None and rev.effective_from >= values["valid_to"]) or (
            rev.effective_to is not None and rev.effective_to <= values["valid_from"]
        ):
            refuse(
                R8.NO_APPROVED_SPEC,
                field="spec_revision_id",
                detail="the revision is not in force within the window of the permit",
            )
    if package is not None:
        if inputs.exists(TechnicalPackage, package).style_revision_id != serial.style_revision_id:
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="technical_package_id", detail="not of this serial")


_FIELDS: Final[Mapping[str, Callable[[Any], Any]]] = {
    "spec_revision_id": lambda v: inputs.optional_ident(v, "spec_revision_id"),
    "technical_package_id": lambda v: inputs.optional_ident(v, "technical_package_id"),
    "material_id": lambda v: inputs.optional_ident(v, "material_id"),
    "required_grade_id": lambda v: inputs.optional_ident(v, "required_grade_id"),
    "accepted_grade_id": lambda v: inputs.optional_ident(v, "accepted_grade_id"),
    "quantity": lambda v: inputs.integer(v, "quantity"),
    "valid_from": lambda v: inputs.moment(v, "valid_from"),
    "valid_to": lambda v: inputs.moment(v, "valid_to"),
    "justification_fa": lambda v: inputs.text(v, "justification_fa", 2000, low=3),
    "customer_consent_document_revision_id": lambda v: inputs.optional_ident(
        v, "customer_consent_document_revision_id"
    ),
}


def _check_content(kind: str, serial: Serial, values: Mapping[str, Any]) -> None:
    """The rules of a whole permit, on creation, after an edit and again before it is decided."""
    _check_grades(kind, values["required_grade_id"], values["accepted_grade_id"])
    if values["valid_from"] >= values["valid_to"]:
        refuse(R8.VALIDITY_WINDOW_INVALID, field="valid_to", detail="the window ends after it begins")
    _check_references(serial, values)
    if values["material_id"] is not None:
        inputs.exists(MaterialItem, values["material_id"])


def _check_order_grade(p: QualityDeviationPermit) -> None:
    """A grade permit is about the grade that the order asks for **now** (DEC-019 Q1; REV-1421): looked at
    when it is sent and at each approval. The release compares once more."""
    if p.kind != DeviationKind.GRADE_DIFFERENCE:
        return
    asked = goods.required_grade(p.serial_id)
    if asked is None or asked.grade is None:
        refuse(
            R8.REQUIRED_GRADE_NOT_MAPPED, field="required_grade_id", detail="the order names no known grade"
        )
    if asked.grade.pk != p.required_grade_id:
        refuse(
            R8.DEVIATION_ORDER_GRADE_CHANGED,
            field="required_grade_id",
            detail="the order asks for another grade than the permit names",
        )


def _check_consent(serial: Serial, consent: DocumentRevision | None, but: uuid.UUID | None = None) -> None:
    """The consent is that of the customer of this serial (DEC-019 Q6; REV-1421): one content is never the
    consent on permits of two customers, rejected ones aside. Several permits of one customer may share a
    file."""
    if consent is None:
        return
    customer = CustomerOrderLine.objects.filter(serial=serial).values("order__customer_id")
    others = QualityDeviationPermit.objects.filter(
        customer_consent_document_revision__sha256=consent.sha256
    ).exclude(state=DeviationState.REJECTED)
    if but is not None:
        others = others.exclude(pk=but)
    of_others = CustomerOrderLine.objects.filter(serial__in=others.values("serial_id"))
    if of_others.exclude(order__customer_id__in=customer).exists():
        refuse(
            R8.DEVIATION_CONSENT_OF_OTHER_CUSTOMER,
            field="customer_consent_document_revision_id",
            detail="this file is the consent of another customer",
        )


def _check_to_decide(p: QualityDeviationPermit) -> None:
    """Everything that has to be true when a permit is sent and again when it is approved."""
    _check_content(p.kind, p.serial, _stored(p))
    _check_window_open(p)
    _check_order_grade(p)
    _check_consent(p.serial, p.customer_consent_document_revision, p.pk)


def _stored(p: QualityDeviationPermit) -> dict[str, Any]:
    return {k: getattr(p, k) for k in _FIELDS}


def _check_window_open(p: QualityDeviationPermit) -> None:
    if p.valid_to <= db_now():
        refuse(R8.DEVIATION_NOT_VALID, field="valid_to", detail="the window of the permit is over")


# ------------------------------------------------------------------------------------------- commands
def create_permit(
    caller: Caller,
    *,
    kind: Any,
    serial_id: Any,
    quantity: Any,
    valid_from: Any,
    valid_to: Any,
    justification_fa: Any,
    spec_revision_id: Any = None,
    technical_package_id: Any = None,
    material_id: Any = None,
    required_grade_id: Any = None,
    accepted_grade_id: Any = None,
    customer_consent_document_revision_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The unit is not asked: it is the unit of the order line of the serial."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        which = inputs.choice(kind, "kind", DeviationKind.values)
        values = {k: check(arguments[k]) for k, check in _FIELDS.items()}
        serial = inputs.exists(Serial, inputs.ident(serial_id, "serial_id"))
        line = CustomerOrderLine.objects.filter(serial=serial).first()
        if line is None or line.uom_id not in UNITS:
            refuse(R8.UNIT_MISMATCH, field="serial_id", detail="the serial has no order line with a unit")
        _check_content(which, serial, values)
        consent = values["customer_consent_document_revision_id"]
        if consent is not None:
            _check_consent(serial, inputs.file_of(caller, consent, "customer_consent_document_revision_id"))
        p = c.create(
            QualityDeviationPermit,
            permit_no=inputs.document_number("DP"),
            kind=which,
            serial=serial,
            unit_id=line.uom_id,
            **values,
        )
        return _record(c, p, "create", "created")

    return run("createDeviationPermit", arguments, work)


def update_permit(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while DRAFT; kind and serial never change."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        new = {k: _FIELDS[k](v) for k, v in inputs.changes(changes, _FIELDS).items()}
        p = c.versioned(
            QualityDeviationPermit, inputs.ident(deviation_permit_id, "deviation_permit_id"), expected_version
        )
        if p.state != "DRAFT":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="a submitted permit does not change")
        _check_content(p.kind, p.serial, {**_stored(p), **new})
        consent = new.get("customer_consent_document_revision_id")
        if consent is not None:
            named = inputs.file_of(
                caller, consent, "customer_consent_document_revision_id", owner=(inputs.PERMIT, p.pk)
            )
            _check_consent(p.serial, named, p.pk)
        c.update(p, **new)
        return _record(c, p, "update", "changed", changed=sorted(new))

    return run("updateDeviationPermit", arguments, work)


def submit_permit(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        p = c.versioned(
            QualityDeviationPermit, inputs.ident(deviation_permit_id, "deviation_permit_id"), expected_version
        )
        _check_to_decide(p)
        c.step(machines.PERMIT, p, "SUBMITTED", submitted_by_id=c.by, submitted_at=Now())
        return _record(c, p, "submit", "submitted", memo)

    return run("submitDeviationPermit", arguments, work)


def approve_permit(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    capacity: Any,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """One approval in one capacity (DEC-019 Q6); the permit is APPROVED with the last one that is needed,
    until then it stays SUBMITTED. Closed for the kinds that are not about a grade (N8-8)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        cap = inputs.choice(capacity, "capacity", DeviationCapacity.values)
        p = c.versioned(
            QualityDeviationPermit, inputs.ident(deviation_permit_id, "deviation_permit_id"), expected_version
        )
        if p.kind != DeviationKind.GRADE_DIFFERENCE:
            gates.require_condition(c.operation, "kind_not_grade", field="deviation_permit_id")
        c.not_author(p, p.submitted_by_id, field="deviation_permit_id")
        if p.state != "SUBMITTED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="a submitted permit is approved")
        needed = needed_capacities(p.kind)
        if cap not in needed:
            refuse(R8.INVALID, field="capacity", detail="this kind of permit does not need that capacity")
        roles = {g.role_code for g in business_grants(caller, PERMISSION[c.operation])}
        if not roles & CAPACITY_ROLES[cap]:
            refuse(R8.DEVIATION_CAPACITY_NOT_HELD, field="capacity")
        given = dict(
            QualityDeviationPermitApproval.objects.filter(permit=p).values_list("capacity", "approved_by_id")
        )
        if c.by in given.values():
            refuse(
                R8.APPROVER_ALREADY_APPROVED,
                field="capacity",
                detail="two different people approve (DEC-019 Q6)",
            )
        if cap in given:
            refuse(R8.STATE_NOT_ALLOWED, field="capacity", detail="already approved in this capacity")
        _check_to_decide(p)
        if p.kind == DeviationKind.GRADE_DIFFERENCE and p.customer_consent_document_revision_id is None:
            refuse(R8.DEVIATION_CONSENT_MISSING, field="customer_consent_document_revision_id")
        with db_guard(field="capacity"):
            QualityDeviationPermitApproval.objects.create(
                permit=p, capacity=cap, note=memo, approved_by_id=c.by
            )
        if needed - {*given, cap}:
            c.update(p)  # the version changes with every approval, so the next approver has to look again
            return _record(c, p, "record_approval", "approval_recorded", capacity=cap)
        c.step(machines.PERMIT, p, "APPROVED", approved_at=Now())
        return _record(c, p, "approve", "approved", capacity=cap)

    return run("approveDeviationPermit", arguments, work)


def reject_permit(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        p = c.versioned(
            QualityDeviationPermit, inputs.ident(deviation_permit_id, "deviation_permit_id"), expected_version
        )
        c.not_author(p, p.submitted_by_id, field="deviation_permit_id")
        c.step(machines.PERMIT, p, "REJECTED", rejected_by_id=c.by, rejected_at=Now(), reject_reason=why)
        return _record(c, p, "reject", "rejected", why)

    return run("rejectDeviationPermit", arguments, work)


def revoke_permit(
    caller: Caller,
    deviation_permit_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        p = c.versioned(
            QualityDeviationPermit, inputs.ident(deviation_permit_id, "deviation_permit_id"), expected_version
        )
        c.not_author(p, p.submitted_by_id, field="deviation_permit_id")
        c.step(machines.PERMIT, p, "REVOKED", revoked_by_id=c.by, revoked_at=Now(), revoke_reason=why)
        return _record(c, p, "revoke", "revoked", why)

    return run("revokeDeviationPermit", arguments, work)


# ------------------------------------------------------------------------------------------- expiry
def _expire_one(permit_id: uuid.UUID, request_id: uuid.UUID | None) -> bool:
    done = False
    with unit_of_work_or_nothing(RequestContext(Actor.system(), request_id=request_id)) as uow:
        p = (
            QualityDeviationPermit.objects.select_for_update(skip_locked=True)
            .filter(pk=permit_id, state="APPROVED", valid_to__lte=db_now())
            .first()
        )
        if p is None:
            raise NothingToDo
        with db_guard():
            QualityDeviationPermit.objects.filter(pk=p.pk).update(state="EXPIRED", updated_by=None)
        p.refresh_from_db()
        uow.audit(
            action=f"{RES}.expire",
            resource_type=RES,
            resource_id=str(p.pk),
            resource_version=p.row_version,
            reason="the window of the permit is over",
        )
        uow.emit(
            event_type=f"{RES}.expired",
            aggregate_type=RES,
            aggregate_id=str(p.pk),
            aggregate_version=p.row_version,
            payload=_payload(p),
        )
        done = True
    return done


def expire_due(*, limit: int = 500, request_id: uuid.UUID | None = None) -> int:
    """System sweep: APPROVED permits whose window is over become EXPIRED. No user
    command, no permission; running it twice changes nothing. Not scheduled yet (08.4 / 08.6 seed the job)."""
    due = QualityDeviationPermit.objects.filter(state="APPROVED", valid_to__lte=db_now())
    ids = list(due.order_by("valid_to", "pk").values_list("pk", flat=True)[: inputs.integer(limit, "limit")])
    return sum(_expire_one(pk, request_id) for pk in ids)
