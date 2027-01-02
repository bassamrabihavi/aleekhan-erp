"""Rows of the HR tables in the shape of ``docs/api/phase10-planned.yaml``. A pay value appears only in
:func:`member_pay_record` and :func:`pay_request`, which only the logged reads of ``pay`` call."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from django.views.decorators.debug import sensitive_variables

from platform_core.costing.policy import HiddenReason, hidden_reason
from platform_core.costing.views import _head, _id, _iso, dec
from platform_core.workforce.models import (
    MemberStatus,
    SkillLevel,
    SkillStatus,
    SkillValidity,
    WorkforceMember,
)

from .models import (
    Certificate,
    CertificateStatus,
    LabourRateRun,
    PayChangeCancellation,
    PayChangeDecision,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
    TrainingRecord,
)


def _schedulable(v: SkillValidity, today: dt.date) -> bool:
    """As the planning snapshot reads it (PHASE_05): the level is not looked at (P10-C4)."""
    return (
        v.status == SkillStatus.APPROVED
        and v.skill_status == SkillLevel.TRAINED
        and v.valid_from <= today
        and (v.valid_to is None or v.valid_to > today)
    )


def member(m: WorkforceMember, skills: Iterable[SkillValidity]) -> dict[str, Any]:
    return {
        "id": str(m.pk),
        "member_name": m.display_label,
        "active": m.status == MemberStatus.ACTIVE,
        "skills": [
            {"skill_validity_id": str(v.pk), "resource_class_id": str(v.resource_class_id)} for v in skills
        ],
    }


def assessment(a: SkillAssessment, today: dt.date) -> dict[str, Any]:
    return {
        **_head(a),
        "member_id": str(a.skill_validity.member_id),
        "skill_validity_id": str(a.skill_validity_id),
        "level": a.level,
        "assessed_on": _iso(a.assessed_on),
        "review_due": _iso(a.review_due),
        "status": a.status,
        "proposed_by": str(a.proposed_by_id),
        "decided_by": _id(a.decided_by_id),
        "decided_at": _iso(a.decided_at),
        "schedulable": _schedulable(a.skill_validity, today),
    }


def certificate(c: Certificate, today: dt.date) -> dict[str, Any]:
    """Shown as EXPIRED from the day after its last valid day, whether or not the sweep has run."""
    over = c.status == CertificateStatus.VALID and c.valid_until is not None and c.valid_until < today
    return {
        **_head(c),
        "member_id": str(c.member_id),
        "resource_class_id": str(c.resource_class_id),
        "title": c.title,
        "issued_on": _iso(c.issued_on),
        "valid_until": _iso(c.valid_until),
        "document_id": _id(c.document_id),
        "status": CertificateStatus.EXPIRED.value if over else c.status,
    }


def training(t: TrainingRecord) -> dict[str, Any]:
    return {
        **_head(t),
        "member_id": str(t.member_id),
        "title": t.title,
        "started_on": _iso(t.started_on),
        "ended_on": _iso(t.ended_on),
        "result": t.result,
        "document_id": _id(t.document_id),
    }


def pay_request_summary(r: PayChangeRequest) -> dict[str, Any]:
    """The answer of every write. It is stored for repeated requests, so it has no name."""
    return {
        **_head(r),
        "request_no": r.request_no,
        "member_id": str(r.member_id),
        "stage": r.stage,
        "effective_from": _iso(r.effective_from),
    }


def pay_request_item(r: PayChangeRequest, waiting_for: str | None, cancelling: bool) -> dict[str, Any]:
    """For the two reads, whose answers are not stored: with the roster label of the person (REV-1262),
    whether its cancellation waits for a decision (P10-D11), and who can decide the request or that now
    (P10-D18); ``None`` = there is nothing to decide."""
    return {
        **pay_request_summary(r),
        "member_name": r.member.display_label,
        "waiting_for": waiting_for,
        "cancellation_open": cancelling,
    }


@sensitive_variables("value")
def pay_request(
    r: PayChangeRequest,
    value: Decimal,
    decisions: Sequence[PayChangeDecision],
    cancellations: Sequence[PayChangeCancellation],
    access_log_id: uuid.UUID,
    waiting_for: str | None,
    cancelling: bool,
) -> dict[str, Any]:
    return {
        **pay_request_item(r, waiting_for, cancelling),
        "proposed_salary_value": dec(value),
        "reason": r.reason,
        "requested_by": str(r.requested_by_id),
        "decisions": [
            {
                "stage": d.stage,
                "decision": d.decision,
                "decided_by": str(d.decided_by_id),
                "decided_at": _iso(d.decided_at),
                "note": d.note,
            }
            for d in decisions
        ],
        "cancellations": [
            {
                "status": c.status,
                "reason": c.reason,
                "requested_by": str(c.requested_by_id),
                "requested_at": _iso(c.created_at),
                "decided_by": _id(c.decided_by_id),
                "decided_at": _iso(c.decided_at),
                "note": c.decision_note,
            }
            for c in cancellations
        ],
        "access_log_id": str(access_log_id),
    }


@sensitive_variables("value")
def member_pay_record(r: PayRecord, value: Decimal, effective_to: dt.date | None) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "member_id": str(r.member_id),
        "salary_value": dec(value),
        "effective_from": _iso(r.effective_from),
        "effective_to": _iso(effective_to),
        "source_request_id": str(r.source_request_id),
    }


def labour_rate_run(r: LabourRateRun) -> dict[str, Any]:
    """The answer to HR: no amount and no member. ``hidden_reason`` as in ``costing.views`` (P10-D8)."""
    why = _hidden(r)
    return {
        "id": str(r.pk),
        "resource_class_id": str(r.resource_class_id),
        "as_of": _iso(r.pay_as_of),
        "member_count": r.member_count,
        "small_group": why == HiddenReason.SMALL_GROUP,
        "hidden_reason": why,
        "rule_version": r.rule_version,
    }


def _hidden(r: LabourRateRun) -> HiddenReason | None:
    return hidden_reason(r.member_count, flagged_small=r.small_group, reveals_pay=r.reveals_pay)


def labour_rate_run_item(r: LabourRateRun) -> dict[str, Any]:
    """For Finance, to propose a rate from: neither the number of members nor their minutes."""
    why = _hidden(r)
    return {
        "id": str(r.pk),
        "resource_class_id": str(r.resource_class_id),
        "as_of": _iso(r.pay_as_of),
        "hidden": why is not None,
        "hidden_reason": why,
    }
