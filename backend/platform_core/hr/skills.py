"""Skill levels, certificates and training (PHASE_10 / 10.3; discovery 5, 6.6, P10-C4).

* A level is detail of a PHASE_05 skill validity and is never read by scheduling. The scale is open (P10-D6,
  ``policy.SKILL_LEVELS``): until it is approved a level is neither proposed nor approved; an old proposal can
  be rejected. Approving ends the approved level of the same validity in the same transaction.
* Nobody writes or decides a record about oneself. A roster entry without a linked user cannot be compared.
* What is said to have happened has happened: an assessment, the issue of a certificate and the end of a
  training are not of a day after today (Tehran). A level of the future would block the skill for good.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from typing import Any, Final

from django.db.models import Q, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.costing.p10common import (
    authorize,
    check_version,
    day,
    edge,
    lock,
    not_maker,
    one,
    text,
    today,
    write,
)
from platform_core.costing.read import Slice, _page, skill_groups
from platform_core.costing.refusals import R10
from platform_core.costing.refusals import refuse as refuse10
from platform_core.documents.models import Document
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.engineering.opc_models import ResourceClass
from platform_core.jobs.sweeps import PAGE, Sweep
from platform_core.workforce.models import SkillStatus, SkillValidity, WorkforceMember

from . import machines, policy, views
from .models import (
    AssessmentStatus,
    Certificate,
    CertificateStatus,
    SkillAssessment,
    TrainingRecord,
    TrainingResult,
)
from .refusals import H10, refuse

READ: Final = "hr.skill.read"
MANAGE: Final = "hr.skill.manage"
APPROVE: Final = "hr.skill.approve"
SKILL: Final = "hr.skill_assessment"
CERTIFICATE: Final = "hr.certificate"
TRAINING: Final = "hr.training_record"
TITLE_MAX: Final = 128
_DEAD: Final = (SkillStatus.REJECTED, SkillStatus.REVOKED, SkillStatus.EXPIRED)


def not_own(caller: Caller, member: WorkforceMember) -> None:
    if member.user_id == caller.user_id:
        refuse(H10.OWN_RECORD, detail="nobody writes or decides a record about oneself")


def _by(caller: Caller) -> dict[str, uuid.UUID]:
    return {"created_by_id": caller.user_id, "updated_by_id": caller.user_id}


def _document(value: Any) -> Document | None:
    return None if value is None else one(Document.objects.all(), value, field="document_id")


# ---------------------------------------------------------------------------------------------- levels
def _level_approved(level: Any) -> int:
    if policy.SKILL_LEVELS is None:
        refuse(H10.SKILL_LEVEL_NOT_APPROVED, field="level", detail="P10-D6: no level scale is approved")
    if isinstance(level, bool) or not isinstance(level, int) or level not in policy.SKILL_LEVELS:
        refuse10(R10.INVALID, field="level", detail="not a level of the approved scale")
    return level


def _past(value: dt.date, *, field: str) -> dt.date:
    if value > today():
        refuse10(R10.INVALID, field=field, detail="the day has not come yet")
    return value


def _usable(validity: SkillValidity) -> None:
    ended = validity.valid_to is not None and validity.valid_to <= today()  # half-open, PHASE_05
    if validity.status in _DEAD or ended:
        refuse10(R10.INVALID, field="skill_validity_id", detail="the skill validity is rejected or has ended")


def propose_assessment(
    caller: Caller,
    *,
    skill_validity_id: Any,
    level: Any,
    assessed_on: Any,
    review_due: Any = None,
    request_id: uuid.UUID | None = None,
) -> SkillAssessment:
    authorize(caller, MANAGE)
    level = _level_approved(level)
    on = _past(day(assessed_on, field="assessed_on"), field="assessed_on")
    due = None if review_due is None else day(review_due, field="review_due")
    if due is not None and due < on:
        refuse10(R10.INVALID, field="review_due", detail="the review is before the assessment")
    with unit_of_work(caller.context(request_id)) as uow:
        validity = one(
            SkillValidity.objects.select_related("member"), skill_validity_id, field="skill_validity_id"
        )
        not_own(caller, validity.member)
        _usable(validity)
        row = SkillAssessment.objects.create(
            skill_validity=validity,
            level=level,
            assessed_on=on,
            review_due=due,
            proposed_by_id=caller.user_id,
            **_by(caller),
        )
        row.refresh_from_db()
        write(uow, SKILL, "propose", "proposed", row, skill_validity_id=validity.pk)
    return row


def decide_assessment(
    caller: Caller,
    assessment_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> SkillAssessment:
    authorize(caller, APPROVE)
    if decision not in ("APPROVE", "REJECT"):
        refuse10(R10.INVALID, field="decision")
    why = text(note, field="note")
    target = AssessmentStatus.APPROVED if decision == "APPROVE" else AssessmentStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        row = lock(SkillAssessment, assessment_id)
        check_version(row, expected_version)
        validity = SkillValidity.objects.select_related("member").get(pk=row.skill_validity_id)
        not_own(caller, validity.member)
        not_maker(caller, row.proposed_by_id, row.created_by_id)
        edge(machines.ASSESSMENT, row.status, target)
        if target == AssessmentStatus.APPROVED:
            _level_approved(row.level)
            _past(row.assessed_on, field="assessed_on")
            _usable(validity)
            old = (
                SkillAssessment.objects.select_for_update()
                .filter(skill_validity=validity, status=AssessmentStatus.APPROVED)
                .first()
            )
            if old is not None:
                if old.assessed_on > row.assessed_on:
                    refuse10(
                        R10.STATE_NOT_ALLOWED,
                        field="assessed_on",
                        detail="a later assessment is already approved",
                    )
                SkillAssessment.objects.filter(pk=old.pk).update(
                    status=AssessmentStatus.SUPERSEDED, updated_by_id=caller.user_id
                )
                old.refresh_from_db()
                write(
                    uow, SKILL, "supersede", "superseded", old,
                    before=AssessmentStatus.APPROVED, skill_validity_id=validity.pk,
                )  # fmt: skip
        SkillAssessment.objects.filter(pk=row.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_note=why,
            updated_by_id=caller.user_id,
        )
        row.refresh_from_db()
        verb, event = (
            ("approve", "approved") if target == AssessmentStatus.APPROVED else ("reject", "rejected")
        )
        write(
            uow, SKILL, verb, event, row,
            before=AssessmentStatus.PROPOSED, skill_validity_id=validity.pk,
        )  # fmt: skip
    return row


# ---------------------------------------------------------------------------------------------- certificates
def create_certificate(
    caller: Caller,
    *,
    member_id: Any,
    resource_class_id: Any,
    title: Any,
    issued_on: Any,
    valid_until: Any = None,
    document_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> Certificate:
    authorize(caller, MANAGE)
    name = text(title, field="title", max_len=TITLE_MAX)
    issued = day(issued_on, field="issued_on")
    if issued > today():
        refuse(H10.CERTIFICATE_DATES_INVALID, field="issued_on", detail="the day has not come yet")
    last = None if valid_until is None else day(valid_until, field="valid_until")
    if last is not None and last < issued:
        refuse(H10.CERTIFICATE_DATES_INVALID, field="valid_until")
    with unit_of_work(caller.context(request_id)) as uow:
        member = one(WorkforceMember.objects.all(), member_id, field="member_id")
        not_own(caller, member)
        row = Certificate.objects.create(
            member=member,
            resource_class=one(ResourceClass.objects.all(), resource_class_id, field="resource_class_id"),
            title=name,
            issued_on=issued,
            valid_until=last,
            document=_document(document_id),
            **_by(caller),
        )
        row.refresh_from_db()
        write(uow, CERTIFICATE, "create", "created", row, member_id=member.pk)
    return row


def revoke_certificate(
    caller: Caller,
    certificate_id: uuid.UUID,
    *,
    reason: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> Certificate:
    authorize(caller, APPROVE)
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id)) as uow:
        row = lock(Certificate, certificate_id)
        check_version(row, expected_version)
        not_own(caller, WorkforceMember.objects.get(pk=row.member_id))
        edge(machines.CERTIFICATE, row.status, CertificateStatus.REVOKED)
        Certificate.objects.filter(pk=row.pk).update(
            status=CertificateStatus.REVOKED,
            revoked_by_id=caller.user_id,
            revoked_at=Now(),
            revoke_reason=why,
            updated_by_id=caller.user_id,
        )
        row.refresh_from_db()
        write(
            uow, CERTIFICATE, "revoke", "revoked", row,
            before=CertificateStatus.VALID, member_id=row.member_id,
        )  # fmt: skip
    return row


def ended_certificates(after: uuid.UUID | None = None) -> QuerySet[Certificate, uuid.UUID]:
    """VALID ones after their last valid day (Tehran), in the order of the sweep."""
    due = Certificate.objects.filter(status=CertificateStatus.VALID, valid_until__lt=today())
    if after is not None:
        due = due.filter(pk__gt=after)
    return due.order_by("pk").values_list("pk", flat=True)


def certificate_sweep(*, page: int = PAGE, request_id: uuid.UUID | None = None) -> Sweep:
    """One run of the job ``certificate_expiry_sweep`` (system actor), one transaction per certificate."""

    def expire(certificate_id: uuid.UUID) -> int:
        done = 0
        with unit_of_work_or_nothing(RequestContext(Actor.system(), request_id=request_id)) as uow:
            row = (
                Certificate.objects.select_for_update()
                .filter(pk=certificate_id, status=CertificateStatus.VALID, valid_until__lt=today())
                .first()
            )
            if row is None:  # another run was first, or it was revoked meanwhile
                raise NothingToDo
            Certificate.objects.filter(pk=row.pk).update(status=CertificateStatus.EXPIRED, updated_by_id=None)
            row.refresh_from_db()
            write(
                uow, CERTIFICATE, "expire", "expired", row,
                before=CertificateStatus.VALID, member_id=row.member_id,
            )  # fmt: skip
            done = 1
        return done

    return Sweep(CERTIFICATE, ended_certificates, expire, page=page)


def expire_certificates(*, limit: int = PAGE, request_id: uuid.UUID | None = None) -> int:
    """A whole :func:`certificate_sweep`; ``SweepIncomplete`` at the end when some could not be expired."""
    return certificate_sweep(page=limit, request_id=request_id).run()


# ---------------------------------------------------------------------------------------------- training
def create_training(
    caller: Caller,
    *,
    member_id: Any,
    title: Any,
    started_on: Any,
    result: Any,
    ended_on: Any = None,
    document_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> TrainingRecord:
    authorize(caller, MANAGE)
    name = text(title, field="title", max_len=TITLE_MAX)
    start = day(started_on, field="started_on")
    if result not in TrainingResult.values:
        refuse10(R10.INVALID, field="result")
    end = None if ended_on is None else _end(ended_on, start)
    if end is not None and result == TrainingResult.IN_PROGRESS:
        refuse10(R10.INVALID, field="ended_on", detail="a training in progress has not ended")
    if result != TrainingResult.IN_PROGRESS:
        _past(start, field="started_on")
    with unit_of_work(caller.context(request_id)) as uow:
        member = one(WorkforceMember.objects.all(), member_id, field="member_id")
        not_own(caller, member)
        row = TrainingRecord.objects.create(
            member=member,
            title=name,
            started_on=start,
            ended_on=end,
            result=result,
            document=_document(document_id),
            **_by(caller),
        )
        row.refresh_from_db()
        write(uow, TRAINING, "create", "created", row, member_id=member.pk)
    return row


def _end(value: Any, start: dt.date) -> dt.date:
    end = day(value, field="ended_on")
    if end < start:
        refuse10(R10.INVALID, field="ended_on", detail="the end is before the start")
    return _past(end, field="ended_on")


def complete_training(
    caller: Caller,
    training_id: uuid.UUID,
    *,
    result: Any,
    ended_on: Any,
    document_id: Any = None,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> TrainingRecord:
    """IN_PROGRESS -> PASSED / NOT_PASSED. Without ``document_id`` the document of the record stays."""
    authorize(caller, MANAGE)
    if result not in (TrainingResult.PASSED, TrainingResult.NOT_PASSED):
        refuse10(R10.INVALID, field="result")
    with unit_of_work(caller.context(request_id)) as uow:
        row = lock(TrainingRecord, training_id)
        check_version(row, expected_version)
        not_own(caller, WorkforceMember.objects.get(pk=row.member_id))
        edge(machines.TRAINING, row.result, result)
        document = _document(document_id)
        TrainingRecord.objects.filter(pk=row.pk).update(
            result=result,
            ended_on=_end(ended_on, row.started_on),
            document_id=row.document_id if document is None else document.pk,
            updated_by_id=caller.user_id,
        )
        row.refresh_from_db()
        write(uow, TRAINING, "complete", "completed", row, member_id=row.member_id)
    return row


# ---------------------------------------------------------------------------------------------- reads
def list_members(caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50) -> Slice[dict[str, Any]]:
    """Names and skill groups of the people (P10-D14). Not the rest of the roster: line, crew, shifts and
    account stay with ``resource.workforce.read``."""
    authorize(caller, READ)
    rows = _page(WorkforceMember.objects.all(), after, limit)
    held: dict[uuid.UUID, list[SkillValidity]] = defaultdict(list)
    now = today()
    for v in SkillValidity.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=now),
        member_id__in=[m.pk for m in rows],
        status=SkillStatus.APPROVED,
    ).order_by("pk"):
        held[v.member_id].append(v)
    return rows.map(lambda m: views.member(m, held[m.pk]))


def list_skill_groups(
    caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, READ)
    return skill_groups(after, limit)


def list_assessments(
    caller: Caller, *, member_id: uuid.UUID | None = None, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, READ)
    qs = SkillAssessment.objects.select_related("skill_validity")
    if member_id is not None:
        qs = qs.filter(skill_validity__member_id=member_id)
    now = today()
    return _page(qs, after, limit).map(lambda a: views.assessment(a, now))


def list_certificates(
    caller: Caller, *, member_id: uuid.UUID | None = None, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, READ)
    qs = Certificate.objects.all()
    if member_id is not None:
        qs = qs.filter(member_id=member_id)
    now = today()
    return _page(qs, after, limit).map(lambda c: views.certificate(c, now))


def list_trainings(
    caller: Caller, *, member_id: uuid.UUID | None = None, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, READ)
    qs = TrainingRecord.objects.all()
    if member_id is not None:
        qs = qs.filter(member_id=member_id)
    return _page(qs, after, limit).map(views.training)
